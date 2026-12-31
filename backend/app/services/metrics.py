"""保留原值，只对同一实验中有明确口径的标量计算差值。"""

import re
import unicodedata
from decimal import Decimal, localcontext
from itertools import combinations

FIELDS = {
    "dataset": "数据集",
    "edition": "版本",
    "task": "任务",
    "split": "划分",
    "protocol": "协议",
    "metric": "指标",
    "definition": "定义",
    "average": "平均方式",
    "unit": "单位",
    "setting": "设置",
    "statistic": "统计口径",
    "direction": "方向",
}
SCALAR = r"[+\-−]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"


def norm(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).replace("−", "-").split())


def scalar(value: str, unit: str) -> tuple[str, str]:
    m = re.fullmatch(f"({SCALAR})" + r"\s*(%)?", norm(value))
    u = norm(unit)
    if not m or (m[2] and u not in ("", "%")):
        return "", u
    return m[1].replace(",", ""), m[2] or u


def audit(row: dict, sources: dict[int, str]) -> dict:
    """字段出现位置与整行支持度分别存储，多个段落命中不等于同一实验。"""
    val, unit = scalar(row["value"], row["unit"])
    evidence = {}
    for field in ("dataset", "setting", "method", "metric", "value"):
        term = norm(row[field])
        if field == "value":
            term = norm(row[field]).removesuffix("%").strip()
        pattern = r"(?<![\w.+\-±/<>≤≥])(?<!\d,)" + re.escape(term)
        if field == "value":
            pattern += (
                r"\s*" + re.escape(unit) if unit else ""
            ) + r"(?![\dA-Za-z]|[.,]\d|\s*(?:[%/±]|[-+]\s*\d|CI\b|\[))"
        else:
            pattern += r"(?![\w-])"
        evidence[field] = [
            i
            for i, s in sources.items()
            if term and (field != "value" or val) and re.search(pattern, norm(s), re.I)
        ]
    same = set(sources).intersection(*map(set, evidence.values()))
    # 不对多列数字或带区间的段落自动建立模型到数值的对应关系。
    verified = False
    for i in same:
        s = norm(sources[i])
        if len(s) > 400 or re.search(
            r"[±≤≥<>]|\d\s*/\s*\d|confidence interval|置信区间", s, re.I
        ):
            continue
        if (
            re.search(r"\b(?:macro|micro|weighted)[ -]?f1\b", s, re.I)
            and row["metric"].lower() == "f1"
        ):
            continue
        if len(re.findall(r"(?<!\w)\d+(?:\.\d+)?\s*%", s)) > 1:
            continue
        if not unit:
            continue
        parts = [norm(row[k]) for k in ("method", "metric")]
        literal = norm(row["value"]).removesuffix("%").strip()
        if re.search(
            re.escape(parts[0])
            + r"[ :;,=|·]+"
            + re.escape(parts[1])
            + r"[ :;,=|·]+"
            + re.escape(literal)
            + r"\s*"
            + re.escape(unit),
            s,
            re.I,
        ):
            verified = True
    # 明确的自然语言归属：数据集、方法、谓词、数值及指标须以固定顺序连续出现。
    # 对“参数量”这种中文条件仅接受完整量词，且参数必须紧跟同一指标。
    for i, s in sources.items():
        ds, method, metric, setting = (
            norm(row[k]) for k in ("dataset", "method", "metric", "setting")
        )
        if (
            not all([ds, method, metric, setting, val, unit])
            or unit != "%"
            or i not in evidence["value"]
        ):
            continue
        if re.search(r"\b(?:our|their|this)\b", method, re.I):
            continue
        dataset_pattern = re.escape(ds).replace(r"\ ", r"\s*")
        phrase = rf"(?:On|For) {dataset_pattern},? (?:the )?{re.escape(method)}(?: model)? (?:obtains|achieves|scores) {re.escape(val)}\s*% {re.escape(metric)}"
        for zh, en in (("闭卷", "closed book "), ("开卷", "open book ")):
            if setting.startswith(zh):
                setting = en + setting[len(zh) :].strip()
        param = re.fullmatch(
            re.escape(method) + r"[,， ]+(\d+(?:\.\d+)?[MBK])参数", setting, re.I
        )
        if param:
            phrase += rf" with {re.escape(param[1])} parameters"
        elif setting != method:
            continue
        text = re.sub(r"(?<=[a-z])-\n(?=[a-z])", "", s)
        if re.search(phrase + r"(?=,|\.|$)", norm(text), re.I):
            verified = True
            for a in evidence.values():
                if i not in a:
                    a.append(i)
    # 结构化原文要求五个字段和单位在同一行唯一对应，表头和跨页碎片仅作提示。
    for n, text in sources.items():
        matching = [
            r
            for r in records(text, str(n))
            if all(r[k] == row[k] for k in ("dataset", "method", "metric", "setting"))
            and r["number"] == val
            and unit == r["normalized_unit"]
        ]
        if (
            len(matching) == 1
            and unit
            and val
            and row["setting"]
            and not matching[0]["pending"]
        ):
            verified = True
            for a in evidence.values():
                if n not in a:
                    a.append(n)
    return {
        "field_refs": evidence,
        "number": val,
        "normalized_unit": unit,
        "pending": not verified,
    }


def records(text: str, key: str) -> list[dict]:
    """仅抽取完整标注的键值行。不得将表头与另一行或另一页随意拼接。"""
    names = {v: k for k, v in {**FIELDS, "method": "方法", "value": "数值"}.items()}
    rows = []
    for line in re.split(r"\n(?=(?:Dataset|数据集)\s*[:=：])", text, flags=re.I):
        raw = {}
        line = re.sub(r";\s*\n", ";", line)
        for pair in re.split("[;；]", line):
            m = re.fullmatch(r"\s*([\w ]+?)\s*[:=：]\s*([^;；]{1,120})\s*", pair)
            if not m:
                continue
            k = names.get(m[1], m[1].lower())
            if k in raw:
                return []
            raw[k] = m[2].strip()
        if not all(raw.get(k) for k in ("dataset", "metric", "value", "method")):
            continue
        value, unit = scalar(raw["value"], raw.get("unit", ""))
        rows.append(
            {
                **{k: raw.get(k, "") for k in FIELDS},
                "method": raw["method"],
                "value": raw["value"],
                "number": value,
                "normalized_unit": unit,
                "refs": [key],
                "pending": not value
                or bool(
                    re.search(
                        r"±|≤|≥|[<>]|confidence interval|置信区间|标准差|\bCI\b",
                        line,
                        re.I,
                    )
                ),
                "note": "",
                "field_refs": {k: [key] for k in raw},
            }
        )
    return rows


def judge(a: dict, b: dict) -> dict:
    reasons = []
    missing = []
    for k, label in FIELDS.items():
        x, y = (
            norm(r.get("normalized_unit" if k == "unit" else k, "")) for r in (a, b)
        )
        if any(
            s.lower()
            in {
                "",
                "-",
                "?",
                "unknown",
                "未报告",
                "未说明",
                "未知",
                "n/a",
                "none",
                "na",
            }
            for s in (x, y)
        ) or (
            k == "split"
            and any(
                s.lower() in {"test", "validation", "train", "测试集", "验证集"}
                for s in (x, y)
            )
        ):
            missing.append(label)
        elif (
            k == "metric"
            and "F1" in (x.upper(), y.upper())
            and x.upper().endswith("F1")
            and y.upper().endswith("F1")
            and not (a.get("average") and b.get("average"))
        ):
            missing.append("F1 平均定义")
        elif x != y:
            reasons.append(f"{label}不同（{x} / {y}）")
    for row in (a, b):
        metric = norm(row["metric"]).lower()
        if "f1" in metric:
            for avg in ("macro", "micro", "weighted"):
                if (
                    avg in metric
                    and row.get("average")
                    and avg not in row["average"].lower()
                ):
                    reasons.append("指标名与平均方式冲突")
    if a["pending"] or b["pending"] or not a["number"] or not b["number"]:
        state = "待核实"
        reasons.append("来源、标量或实验归属未核实")
    elif reasons:
        state = "条件不同"
    elif (
        missing
        or a.get("direction")
        not in ("higher", "lower", "越高越好", "越低越好", "↑", "↓")
        or a["normalized_unit"]
        not in (
            "%",
            "ms",
            "s",
            "ratio",
            "比例",
            "分",
            "points",
            "秒",
            "毫秒",
            "MB",
            "GB",
        )
    ):
        state = "信息不足"
        if not missing:
            reasons.append("单位或方向未明确支持")
    else:
        state = "条件一致"
    if missing:
        reasons.append("缺少明确的" + "、".join(missing))
    result = {
        "left": a["id"],
        "right": b["id"],
        "state": state,
        "reason": "；".join(reasons)
        or "各项口径一致，当前值减基准值，不代表统计显著性",
    }
    if state == "条件一致":
        with localcontext() as ctx:
            ctx.prec = 260
            delta = Decimal(b["number"]) - Decimal(a["number"])
            result.update(
                delta=format(delta, "f"),
                reverse=format(-delta, "f"),
                unit="百分点" if a["normalized_unit"] == "%" else a["normalized_unit"],
            )
    return result


def pairs(rows: list[dict]) -> list[dict]:
    return [judge(a, b) for a, b in combinations(rows, 2) if a["id"][0] != b["id"][0]]
