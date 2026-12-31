"""生成不含模型结果的对比验收 PDF。目标均在物理页 2，参考文献干扰行在第 3 页。"""

from pathlib import Path

import pymupdf

OUT = Path(__file__).resolve().parents[1] / ".runtime" / "comparison-samples"


def sample(letter: str) -> bytes:
    doc = pymupdf.open()
    title = f"Study {letter}"
    intro = doc.new_page()
    if letter == "Scan":
        intro.draw_rect((45, 65, 190, 195))
    else:
        intro.insert_text((46, 92), "Abstract")
        intro.insert_text(
            (46, 114),
            f"Training method {letter} for topic classification on documents.",
        )
        intro.insert_text((46, 165), "研究对象是中英文文本。", fontname="china-s")
        page = doc.new_page()
        page.insert_text((46, 78), "Results", fontsize=15)
        dataset = "Y" if letter == "C" else "X"
        value = {"A": "84%", "B": "87%", "C": "92%", "D": "0.89"}[letter]
        lines = [
            f"Dataset: {dataset}; Edition: v1; Task: classification; Method: model {letter};"
        ]
        if letter != "D":
            lines += [
                "Split: test S1; Protocol: P; Metric: Macro-F1; Definition: harmonic precision recall;",
                "Average: macro; Setting: fixed; Statistic: single run; Direction: higher;",
            ]
        else:
            lines += ["Metric: F1;"]
        lines.append("Value: " + value)
        page.insert_text((46, 112), "\n".join(lines), fontsize=11)
        page.insert_text((46, 230), "Limitations")
        page.insert_text(
            (46, 251),
            f"The evaluation of model {letter} does not address out-of-domain data.",
        )
        refs = doc.new_page()
        refs.insert_text((46, 92), "References")
        refs.insert_text(
            (46, 124), "Dataset: Z; Method: prior work; Metric: Macro-F1; Value: 99%"
        )
    doc.set_metadata(
        {"title": title, "author": "PaperFlow Lab", "creationDate": "D:20250101"}
    )
    return doc.tobytes()


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for tag in [*"ABCD", "Scan"]:
        (OUT / (tag + ".pdf")).write_bytes(sample(tag))
