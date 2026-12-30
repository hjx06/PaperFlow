import type { Citation } from "./library";
// 公开书目仅在访客页面本地检索。来源为对应 ACL Anthology 记录的 BibTeX。
export const examples: Citation[] = [
  {
    id: 1,
    title:
      "arXiv2Table: Toward Realistic Benchmarking and Evaluation for LLM-Based Literature-Review Table Generation",
    authors: "Weiqi Wang, Jiefu Ou, Yangqiu Song, Benjamin Van Durme, Daniel Khashabi",
    year: 2026,
    venue: "ACL",
    doi: "10.18653/v1/2026.acl-long.346",
    source: "https://aclanthology.org/2026.acl-long.346/",
  },
  {
    id: 2,
    title:
      "Towards Multi-Document Question Answering in Scientific Literature: Pipeline, Dataset, and Evaluation",
    authors: "Hui Huang, Julien Velcin, Yacine Kessaci",
    year: 2025,
    venue: "Findings of EMNLP",
    doi: "10.18653/v1/2025.findings-emnlp.576",
    source: "https://aclanthology.org/2025.findings-emnlp.576/",
  },
  {
    id: 3,
    title: "LongCite: Enabling LLMs to Generate Fine-grained Citations in Long-Context QA",
    authors:
      "Jiajie Zhang, Yushi Bai, Xin Lv, Wanjun Gu, Danqing Liu, Minhao Zou, Shulin Cao, Lei Hou, Yuxiao Dong, Ling Feng, Juanzi Li",
    year: 2025,
    venue: "Findings of ACL",
    doi: "10.18653/v1/2025.findings-acl.264",
    source: "https://aclanthology.org/2025.findings-acl.264/",
  },
];
