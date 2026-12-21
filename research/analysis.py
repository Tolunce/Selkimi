"""Reproducible numerical work. Also distributed as a standalone replay script."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import random
import zipfile
from pathlib import Path

LIMIT = 16_000_000
SEED = 1729


def demo():
    rng = random.Random(SEED)
    rows = ["input,signal"]
    for i in range(96):
        x = i / 10
        rows.append(f"{x:.1f},{1.2 + 0.68*x + rng.gauss(0, .92):.6f}")
    return ("\n".join(rows) + "\n").encode()


def rows(data, suffix):
    if len(data) > LIMIT:
        raise ValueError("数据表不能超过 16 MB。")
    if suffix.lower() == ".xlsx":
        import openpyxl
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if sum(i.file_size for i in z.infolist()) > 80_000_000:
                raise ValueError("请先将工作簿的目标工作表另存为 CSV。")
        book = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True, keep_links=False)
        try:
            sheet = book.worksheets[0]
            if (sheet.max_column or 0) > 256 or (sheet.max_row or 0) > 100001:
                raise ValueError("请将首张表精简到 256 列、10 万条记录以内。")
            yield from sheet.values
        finally:
            book.close()
    else:
        try:
            body = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            body = data.decode("gb18030")
        yield from csv.reader(io.StringIO(body, newline=""), delimiter="\t" if suffix == ".tsv" else ",")


def headers(data, suffix):
    stream = rows(data, suffix)
    try:
        names = [str(x if x is not None else "").strip() for x in next(stream, ())]
    finally:
        stream.close()
    if not names or len(names) > 256 or len(set(names)) != len(names) or any(
            not x or len(x) > 100 or not x.isprintable() for x in names):
        raise ValueError("首行需要 1 至 256 个不重复的非空列名，每个不超过 100 字。")
    return names


def number(value):
    if isinstance(value, bool):
        return None
    try:
        v = float(value)
    except (TypeError, OverflowError, ValueError):
        return None
    if not math.isfinite(v):
        return None
    if abs(v) > 1e45:
        raise ValueError("数值过大。请先换算单位。")
    return v


def choose_columns(data, suffix):
    import itertools
    names = headers(data, suffix)
    stream = rows(data, suffix)
    next(stream)
    try:
        sample = list(itertools.islice(stream, 200))
    finally:
        stream.close()
    numeric = [n for j, n in enumerate(names) if sample and
               sum(j < len(r) and number(r[j]) is not None for r in sample) >= .8 * len(sample)]
    return names, numeric


def measure(data, cfg, folder):
    import numpy as np
    method, x, y = (cfg[k] for k in ("method", "x", "y"))
    if method not in {"describe", "groups", "benchmark"}:
        raise ValueError("请选择分析方法。")
    suffix = Path(cfg["table"]).suffix
    names = headers(data, suffix)
    if y not in names or (method != "describe" and (x not in names or x == y)):
        raise ValueError("请检查列名，分组或预测变量与结果变量必须不同。")
    yi, xi = names.index(y), names.index(x) if method != "describe" else 0
    stream = rows(data, suffix)
    next(stream)
    pairs, total = [], 0
    for line, r in enumerate(stream, 2):
        if line > 100001:
            raise ValueError("最多分析 10 万条记录，请先拆分数据表。")
        total += 1
        if not r or all(v in (None, "") for v in r):
            continue
        if len(r) != len(names):
            raise ValueError(f"第 {line} 条记录列数不一致，请检查分隔符。")
        b = number(r[yi])
        if method == "groups":
            a = "" if r[xi] is None else str(r[xi]).strip()
            if len(a) > 48 or not a.isprintable():
                raise ValueError("分组名请使用不超过 48 字的短标签。")
            if not a:
                continue
        else:
            a = number(r[xi]) if method == "benchmark" else 0
        if a is not None and b is not None:
            pairs.append((a, b))
    n = len(pairs)
    if n < 2:
        raise ValueError("有效记录不足两行。请检查结果列是否为数值、首张表是否有数据。")
    v = np.array([p[1] for p in pairs], dtype=float)
    info = dict(n=n, total=total, excluded=total-n, y=y, x=x, method=method,
                mean=float(v.mean()), sd=float(v.std(ddof=1)), median=float(np.median(v)),
                minimum=float(v.min()), maximum=float(v.max()))
    lines = [f"共 {total} 行，纳入 {n} 行，排除 {total-n} 行（空行、缺失或无法解析的所选值）。",
             f"{y} 的均值为 {v.mean():.6g}，样本标准差为 {v.std(ddof=1):.6g}，中位数为 {np.median(v):.6g}，范围为 {v.min():.6g} 至 {v.max():.6g}。"]
    fields = ["group", "n", "mean", "sample_sd", "median", "min", "max"]
    table = [["all", n, *[info[k] for k in ("mean", "sd", "median", "minimum", "maximum")]]]
    chart_data = None
    if method == "benchmark":
        if n < 10:
            raise ValueError("五折对照实验至少需要 10 条有效记录。小样本可先用描述统计。")
        u = np.array([p[0] for p in pairs], dtype=float)
        pred, base = np.empty(n), np.empty(n)
        folds = []
        for i, test in enumerate(np.array_split(np.random.default_rng(SEED).permutation(n), 5)):
            train = np.ones(n, dtype=bool)
            train[test] = False
            xu, yv = u[train], v[train]
            diff = xu - xu.mean()
            if np.ptp(xu) == 0 or np.dot(diff, diff) <= 0:
                raise ValueError("某个训练折的预测变量没有足够变化，无法拟合。")
            slope = (diff @ (yv - yv.mean())) / (diff @ diff)
            base[test] = yv.mean()
            pred[test] = yv.mean() + slope * (u[test] - xu.mean())
            folds.append([i+1, len(test), float(np.mean(abs(v[test]-base[test]))),
                          float(np.mean(abs(v[test]-pred[test])))])
        if not np.isfinite(pred).all():
            raise ValueError("预测出现非有限值，请调整单位。")
        ma, mb = float(np.mean(abs(v-base))), float(np.mean(abs(v-pred)))
        info.update(seed=SEED, baseline_mae=ma, linear_mae=mb, folds=folds)
        fields = ["fold", "n_test", "mean_baseline_MAE", "linear_MAE"]
        table = folds + [["pooled", n, ma, mb]]
        lines += [f"用 {x} 预测 {y}。随机五折交叉验证（种子 {SEED}），各折仅用训练集拟合带截距的一元最小二乘和均值基线。",
                  f"汇总全部折外预测，均值基线的平均绝对误差为 {ma:.6g}，线性模型为 {mb:.6g}，后者减前者为 {mb-ma:+.6g}。",
                  "仅适合可交换的独立样本。时间序列、重复测量或按受试者聚类的数据需要重新划分，不能据此推断因果。"]
        chart_data = (v, pred, np.asarray(folds))
        caption = "左图为观测值与折外预测，虚线表示完全一致。右图为五个测试折的平均绝对误差，数值越小越好。"
    elif method == "groups":
        groups = sorted({a for a, _ in pairs})
        if not 2 <= len(groups) <= 12:
            raise ValueError("分组比较需要 2 至 12 个非空组，请检查分组列。")
        table = []
        chart_data = []
        for idx, g in enumerate(groups, 1):
            values = np.array([b for a, b in pairs if a == g])
            sd = float(values.std(ddof=1)) if len(values)>1 else None
            table.append([g, len(values), float(values.mean()), sd, float(np.median(values)),
                          float(values.min()), float(values.max())])
            lines.append(f"G{idx} · {g}（n={len(values)}）均值 {values.mean():.6g}，中位数 {np.median(values):.6g}，样本标准差 {format(sd,'.6g') if sd is not None else '不可估计'}。")
            chart_data.append(values)
        info["groups"] = [dict(zip(fields, row)) for row in table]
        caption = f"按 {x} 分组。箱体为四分位距，横线为中位数，须延伸到 1.5 倍四分位距内最远的观测。点为原始值，组号对应结果表顺序。"
        lines.append("只比较样本分布，未做显著性检验或调整混杂因素。")
    else:
        chart_data = v
        caption = "左图为等宽分箱的频数分布，右图为经验累积分布。两图使用相同的有效记录。"
    info.update(summary="\n".join(lines), caption=caption)
    with (folder/"results.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(fields)
        for row in table:
            writer.writerow(["'"+s if isinstance(s, str) and s.startswith(("=", "+", "-", "@")) else s for s in row])
    (folder/"results.json").write_text(json.dumps(info, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf8")
    plot(folder, cfg, info, chart_data)
    return info


def plot(folder, cfg, info, values):
    import numpy as np
    import matplotlib as mpl
    from matplotlib.figure import Figure
    from matplotlib import font_manager
    fonts = {f.name for f in font_manager.fontManager.ttflist}
    family = next((n for n in ("Microsoft YaHei", "Noto Sans CJK SC", "SimHei") if n in fonts), "DejaVu Sans")
    pine, rust, grey = "#086456", "#b14b25", "#65746f"
    def short(s):
        return s if len(s) <= 25 else s[:20]+"…"
    with mpl.rc_context({"font.family": family, "font.size": 9, "pdf.fonttype": 42,
                         "axes.spines.right": False, "axes.spines.top": False, "text.parse_math": False,
                         "text.usetex": False, "axes.unicode_minus": False, "axes.edgecolor": grey,
                         "xtick.color": "#35443f", "ytick.color": "#35443f", "svg.hashsalt": "selkimi"}):
        method, y = cfg["method"], short(info["y"])
        fig = Figure(figsize=(7.15, 3.3), layout="constrained")
        if method == "groups":
            ax = fig.subplots()
            ax.boxplot(values, showfliers=False, widths=.52, medianprops={"color": rust, "lw": 1.6},
                       boxprops={"color": pine})
            rng = np.random.default_rng(SEED)
            for i, v in enumerate(values, 1):
                ax.scatter(i+rng.uniform(-.16, .16, len(v)), v, color=pine, s=9, alpha=.5, rasterized=len(v)>2000)
            ax.set(xticks=range(1, len(values)+1), xticklabels=[f"G{i+1}" for i in range(len(values))],
                   ylabel=y, xlabel=short(info["x"]))
        else:
            a, b = fig.subplots(1, 2)
            if method == "benchmark":
                v, pred, folds = values
                bounds = [min(min(v), min(pred)), max(max(v), max(pred))]
                a.plot(bounds, bounds, "--", color=grey, lw=1)
                a.scatter(v, pred, s=12, color=pine, alpha=.62, rasterized=len(v)>2000)
                a.set(xlabel=f"Observed · {y}", ylabel="Out-of-fold prediction")
                a.set_aspect("equal", adjustable="box")
                for col, label, color, marker in [(2, "Mean baseline", rust, "s"), (3, "Linear fit", pine, "o")]:
                    b.scatter(folds[:, 0]+(-.07 if col==2 else .07), folds[:, col], marker=marker, s=26, color=color, label=label)
                b.set(xlabel="Test fold", ylabel="Mean absolute error", xticks=range(1,6), ylim=(0, max(folds[:,2:].max()*1.45, 1e-12)))
                b.legend(frameon=False, loc="upper right", fontsize=8)
            else:
                a.hist(values, bins=min(45, math.ceil(math.sqrt(len(values)))), color=pine, edgecolor="white")
                a.set(xlabel=y, ylabel="Count")
                b.ecdf(values, color=rust, lw=1.8)
                b.set(xlabel=y, ylabel="Cumulative proportion", ylim=(-.02, 1.02))
            for ax, label in [(a,"a"),(b,"b")]:
                ax.set_title(label, loc="left", fontweight="bold")
        for ax in fig.axes:
            ax.set_axisbelow(True)
            ax.grid(axis="y", lw=.6, color="#e2e7e6")
        if cfg.get("demo"):
            fig.suptitle("SYNTHETIC DATA    /    DEMO ONLY", fontsize=10, color=rust)
        for suffix in ("png", "svg", "pdf"):
            fig.savefig(folder/("figure."+suffix), dpi=300)


if __name__ == "__main__":
    import argparse
    cli = argparse.ArgumentParser(description="Reproduce the analysis with the original input file.")
    cli.add_argument("table", type=Path)
    cli.add_argument("--out", type=Path, default=Path("replay"))
    args = cli.parse_args()
    config = json.loads(Path(__file__).with_name("analysis.json").read_text(encoding="utf8"))
    data = args.table.read_bytes()
    if hashlib.sha256(data).hexdigest() != config["sha256"]:
        raise SystemExit("输入文件与归档的 SHA-256 不一致，未运行。")
    args.out.mkdir(parents=True, exist_ok=False)
    print(measure(data, config, args.out)["summary"])
