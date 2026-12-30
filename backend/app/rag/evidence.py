from pydantic import BaseModel, PositiveInt


class Evidence(BaseModel):
    """后续检索结果使用一基页码及 PDF 页面坐标，便于双栏阅读器反查。"""

    paper_id: PositiveInt
    page: PositiveInt
    boxes: list[tuple[float, float, float, float]]
    text: str
    citation: PositiveInt
