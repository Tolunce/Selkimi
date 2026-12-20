"""Offline routing signals plus Chinese intent rules for Tolunce-1."""
import json
import re
import shutil
import subprocess
from functools import lru_cache
from pathlib import Path

CORE = Path(__file__).parent / "router" / "classify.mjs"
HARD = re.compile(r"系统设计|架构设计|架构评审|设计.{0,16}架构|高并发|分布式一致性|严格证明|推导|根因|死锁|竞态|并发安全|安全审计|代码审查|权衡|架构决策|证明.{1,40}(定理|无理数|收敛|正确性)|严谨论证|深度分析|复杂度分析|race condition|deadlock|prove that|architectural trade",re.I)
EASY = re.compile(r"^.{0,13}?(翻译|润色|改写|提取|转成|格式化|去重|归类|摘要|总结|排序|列出|解释一下)|^(translate|summarize|format|extract)\b",re.I)
PROJECT = re.compile(r"本项目|这个项目|项目里|仓库|目录|源码|代码库|哪个文件|入口文件|当前工程|调用链|模块|依赖|文件夹|项目结构|这个功能|这个函数|该函数|报错|运行失败|单元测试|项目的|启动命令|配置文件|代码位置|[\w.-]+\.(pyw?|tsx?|jsx?|css|java|cpp|html|json|vue|go|rs|md)\b",re.I)
FOLLOW = re.compile(r"^(继续|接着|上面|刚才|之前|上一步|还有呢|然后呢|再来|那它|再检查|接下来|按这个|照这个|再改|同样|改一下|再加)")
READONLY = re.compile(r"不要.{0,4}(改|写|动)|不改|别改|只读|只看|仅查|只查|先看|只分析|只解释|先分析|仅分析|只给|如何|怎么|能否|是否|为什么|有什么问题|建议|可行吗|原因|不动|评估一下|先说")
WRITE = re.compile(r"修复|修改|重构|添加|写入|更新|改成|改为|优化|实现|新增|编写|新建|替换|改一下|加一个|开发|调整|删掉|移除|改掉|修一下|加上|改下|改进|修好|增加|重写|补上")
MIXED = re.compile(r"分工|协作|分别负责|先.{1,55}(再|然后|最后)|交给.{0,8}审|回传.{0,6}GPT|DS.{0,20}GPT",re.I)
DIRECT = re.compile(r"^(?:请|帮我|这次|这次请|本轮)?(?:只用|仅用|只让|仅让|指定|用|交给)\s*(GPT|DS|DeepSeek)(?![a-zA-Z])",re.I)

@lru_cache(maxsize=96)
def score(text):
    bundled=Path.home()/".cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node.exe"
    node=str(bundled) if bundled.is_file() else shutil.which("node")
    try:
        process=subprocess.run([node,str(CORE)],input=json.dumps([text]).encode(),capture_output=True,
                               timeout=4,check=True,creationflags=subprocess.CREATE_NO_WINDOW)
        return json.loads(process.stdout)[0]
    except (OSError,TypeError,ValueError,subprocess.SubprocessError,IndexError):
        return {"tier":None,"offline":True}

def request(text):
    return re.split(r"\n(?:材料|原文|正文|附件|待处理文本|\x60\x60\x60)",text,1)[0][:1800].strip()

def project_access(text,current,found,previous):
    query=request(text)
    if not found:return "none"
    if re.match(r"^(?:你好|谢谢|早上好|晚上好|在吗)[!！。？? ]*$",query):return "none"
    named=found!=current or Path(found).name.casefold() in query.casefold()
    if not named:
        if re.search("换个话题|与项目无关|不看项目|不用项目|不要读项目",query):return "none"
        if EASY.search(query) and not PROJECT.search(query):return "none"
        if not (PROJECT.search(query) or re.search("项目|工程|查一下代码|查找代码",query)
                or previous=="handoff" and (FOLLOW.search(query) or WRITE.search(query) or re.search("在哪|哪里|用的什么|它的|逻辑|这里",query))):
            return "none"
    if READONLY.search(query) or EASY.search(query) and not PROJECT.search(query):return "read"
    return "write" if WRITE.search(query) else "read"

def decide(text,mode,previous=None,scope="none"):
    query=request(text)
    raw=score(query)
    tier=raw.get("tier")
    def pick(outcome,why):
        return dict(outcome=outcome,complexity={"ds":"simple","gpt":"complex","team":"medium","assess":"medium"}[outcome],
                    why=why,source="本地备用规则" if raw.get("offline") else "ClawRouter",tier=tier,confidence=raw.get("confidence"))
    if scope=="write":return pick("team","DS 编码并校验差异，GPT 审查一次后写入")
    if scope=="read":
        if mode=="team" or HARD.search(query) or re.search("审查|评审|请GPT|架构|风险|审计|深入|排查",query,re.I) or tier in ("COMPLEX","REASONING"):
            return pick("team","DS 提取源码证据，GPT 复核关键结论")
        return pick("ds","只读定位和引用由 DS 完成，可按需追加 GPT 复核")
    if mode=="team":return pick("team","按指定协作模式分工")
    forced=DIRECT.search(query)
    if forced:return pick("gpt" if forced[1].lower()=="gpt" else "ds","按本轮指定的模型处理")
    if EASY.search(query) and not MIXED.search(query):return pick("ds","提取、整理或改写由 DS 直接完成")
    if MIXED.search(query) and (HARD.search(query) or re.search("协作|分工|GPT|审查|决策|评审",query,re.I)):
        return pick("team","DS 先完成整理或草拟，GPT 集中复核一次")
    if re.search("GPT.{0,8}(?:规划|出方案|拟定)|先规划|先出方案",query,re.I):return pick("team","按要求由 GPT 规划，DS 执行")
    if HARD.search(query) or tier in ("COMPLEX","REASONING"):return pick("gpt","需要严谨推理或关键技术判断")
    if previous=="gpt" and FOLLOW.search(query):return pick("gpt","延续上一轮 GPT 上下文")
    if re.search("你好|谢谢|写.{0,10}(函数|脚本|正则|示例)|简单.{0,5}代码|翻译|摘要|润色|批量整理",query):return pick("ds","日常请求或常规实现，直接交给 DS")
    if tier=="SIMPLE" and not re.search("方案|分析|推理|比较|调试|排查|设计|审查|评估|判断|规划",query):
        return pick("ds","本地评分为简单任务")
    return pick("assess","意图或难度不明确，交由 DS Flash 补充判断")
