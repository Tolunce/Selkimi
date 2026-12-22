"""Local recurring prompts. Only the desktop user can enable a schedule."""
import datetime as dt
import time
import uuid
from flash import SENSITIVE


def parse(expression):
    fields = str(expression).split()
    if len(fields)!=5 or len(expression)>100:
        raise ValueError("请用五段 Cron 表达式，顺序为分、时、日、月、星期，周日为 0。")
    result=[]
    for field,(lo,hi) in zip(fields,[(0,59),(0,23),(1,31),(1,12),(0,6)]):
        values=set()
        for chunk in field.split(","):
            span,sep,step=chunk.partition("/")
            stride=int(step) if sep else 1
            start,_,end=span.partition("-")
            a,b=(lo,hi) if span=="*" else (int(start),int(end or start))
            if not lo<=a<=b<=hi or not 1<=stride<=hi+1 or (sep and span!="*" and not end):
                raise ValueError("Cron 时间范围或步长无效。")
            values.update(range(a,b+1,stride))
        result.append(values)
    return result


def due(expr, now):
    minute,hour,day,month,dow=parse(expr)
    d=now.day in day
    w=(now.weekday()+1)%7 in dow
    matches=(d or w) if len(day)<31 and len(dow)<7 else (d and w)
    return now.minute in minute and now.hour in hour and now.month in month and matches


def edit(t, name, args, user=False):
    items=list(t.get("researchCrons",[]))
    if name=="CronList":
        return items
    if name=="CronCreate":
        expr=str(args.get("cron","")).strip()
        parse(expr)
        prompt=str(args.get("prompt","")).strip()
        if not 1<=len(prompt)<=4000 or SENSITIVE.search(prompt) or len(items)>=12:
            raise ValueError("请提供脱敏的定时任务，每个项目最多 12 条。")
        row=dict(id=uuid.uuid4().hex[:12],cron=expr,prompt=prompt,enabled=False,status="待用户启用")
        items.append(row)
    else:
        row=next((dict(x) for x in items if x["id"]==args.get("id")),None)
        if not row:raise ValueError("定时任务不存在。")
        items.remove(row)
        if name=="CronToggle" and user:
            if t.get("researchConfig",{}).get("local") or t.get("researchConfig",{}).get("demo"):
                raise ValueError("请先保存模型协作设置。")
            row.update(enabled=not row["enabled"],lastMinute=int(time.time()/60))
            row["status"]="已启用" if row["enabled"] else "已暂停"
            items.append(row)
        elif name!="CronDelete":raise ValueError("不支持该操作。")
    t["researchCrons"]=items
    return row


def tick(jobs, epoch=None):
    epoch=time.time() if epoch is None else epoch
    now=dt.datetime.fromtimestamp(epoch)
    minute=int(epoch/60)
    with jobs.lock:
        for t in list(jobs.tasks.values()):
            for row in list(t.get("researchCrons",[])):
                if not row["enabled"] or row.get("lastMinute",-1)>=minute:continue
                try:
                    if not due(row["cron"],now):continue
                    row["lastMinute"]=minute
                    if not t["groupFlow"].get("researchMode"):raise ValueError("项目已切换")
                    if t["id"] in jobs.active:
                        row["status"]="项目忙，本次跳过"
                    else:
                        cfg=dict(t.get("researchConfig") or {})
                        if cfg.get("local") or cfg.get("demo"):raise ValueError("当前为本地处理")
                        cfg.update(query="",demo=False)
                        jobs.group_send(t,dict(text=row["prompt"],research=cfg))
                        row["status"]=now.strftime("%m-%d %H:%M")+" 已启动"
                except Exception as exc:
                    row.update(enabled=False,status="已暂停 · "+str(exc)[:120])
                jobs.save(t)
