"""入库节点共享的状态契约和固定调试输入。"""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from .tables import Table
from .document_metadata import DocumentMetadata

if TYPE_CHECKING:
    from app.adapters.mineru_content import MineruResult


@dataclass(frozen=True)
class ContentBlock:
    """保留段落位置，供后面的切片和图表说明引用。"""

    paragraph: int  # 段落在样例中的位置，从 1 起
    text: str  # 该阶段的段落文字
    start_line: int | None = None  # 原文起始行
    end_line: int | None = None  # 原文结束行（含）
    page: int | None = None  # PDF 物理页码
    section: str | None = None  # 完整章节路径
    source_path: str = ""  # JSON 来源
    table: Table | None = None  # 原始表
    bbox: tuple[float, ...] = ()  # PDF 坐标
    record_metadata: DocumentMetadata | None = None  # 独立记录主体


@dataclass(frozen=True)
class FigureSource:
    """已定位的 PDF 图片。"""

    page: int | None  # PDF 物理页码
    caption: str  # 紧邻原图的原文图注
    image: bytes  # PNG 图片内容


@dataclass(frozen=True)
class FigureDescription:
    """关联图注所在段落与模拟说明。"""

    paragraph: int  # 图注所在的原段落
    description: str  # 生成说明
    asset_id: str | None = None  # 原图标识
    page: int | None = None  # 物理页
    caption: str = ""  # 原图注
    kind: str = ""  # 模型识别的图表类型
    title: str = ""  # 模型识别的标题


@dataclass(frozen=True)
class Chunk:
    """从内容块构造的可定位切片。"""

    chunk_id: str  # 在同一文档内稳定的切片标识
    paragraph: int  # 来源段落的位置
    text: str  # 清洗后的切片正文
    start_line: int | None = None  # 原文起始行
    end_line: int | None = None  # 原文结束行（含）
    paragraph_offset: int | None = None  # 切片在原始段落内的字符偏移
    page: int | None = None  # PDF 物理页码
    section: str | None = None  # 完整章节路径
    source_path: str = ""  # JSON 来源
    table: Table | None = None  # 原始表
    bbox: tuple[float, ...] = ()  # PDF 坐标
    record_metadata: DocumentMetadata | None = None  # 独立记录主体
    asset_id: str | None = None  # 图表切片的原图标识
    figure_kind: str | None = None  # 图表类型
    figure_title: str | None = None  # 图表标题
    chunk_type: str = "text"  # 正文、表、行或图片
    source_path: str = ""  # 原始结构路径
    spans: tuple[tuple[int,int,int], ...] = ()  # 段落、偏移、长度
    table_id: str = ""  # 文档内唯一表键
    parent_chunk_id: str = ""  # 父表键
    row_index: int = 0  # 一起算的行号
    row_count: int = 0  # 不含表头
    quality: str = ""  # 抽取质量
    context: str = ""  # 标题、表头及上文
    subject: str = ""  # 切片涉及的主体
    bbox: tuple[float, ...] = ()  # 坐标
    report_year: int | None = None  # 所属报告期


@dataclass(frozen=True)
class SearchText:
    """供后续编码使用的检索文本。"""

    chunk_id: str  # 对应的切片标识
    text: str  # 拼接定位信息及图表说明后的文本


@dataclass(frozen=True)
class Embedding:
    """与切片对应的编码向量。"""

    chunk_id: str  # 对应的切片标识
    values: tuple[float, ...]  # 模型编码或离线样例数值
    sparse: tuple[tuple[int, float], ...] = ()  # BGE-M3 学习稀疏词权重


@dataclass(frozen=True)
class Relation:
    """带切片来源的三元组。"""

    subject: str  # 主体
    predicate: str  # 关系
    object_name: str  # 客体名称
    chunk_id: str  # 提供证据的切片标识
    quote: str | None = None  # 原文中的逐字摘录
    year: int | None = None  # 摘录明确给出的报告年份
    page: int | None = None  # 证据所在物理页
    section: str | None = None  # 证据所属章节


@dataclass(frozen=True)
class SimulatedResult:
    """离线检查通过后得到的模拟发布摘要。"""

    indexed_chunk_count: int  # 模拟索引中覆盖的切片数量
    relation_count: int  # 通过来源检查的关系数量
    simulated: bool = True  # 标识离线模拟


@dataclass(frozen=True)
class PublishedResult:
    """真实索引核验通过后的发布摘要。"""

    indexed_chunk_count: int  # 回读通过的切片数量
    relation_count: int  # 回读通过的关系数量
    vector_collection: str  # 已发布版本对应的向量集合


@dataclass(frozen=True)
class IngestState:
    """任务输入和各节点的输出，按流程顺序排列。"""

    task_id: str  # 任务标识，用于日志定位
    knowledge_base_id: str  # 目标知识库标识
    document_id: str  # 当前文档标识
    filename: str  # 文档显示名称
    sample_text: str  # 内存中的虚构年报文本
    validated: bool = False  # a 校验通过时置为真
    blocks: tuple[ContentBlock, ...] = ()  # b 解析得到的段落
    cleaned_blocks: tuple[ContentBlock, ...] = ()  # c 清洗后的段落
    figure_descriptions: tuple[FigureDescription, ...] = ()  # d 模拟说明
    chunks: tuple[Chunk, ...] = ()  # e 切片及其来源
    search_texts: tuple[SearchText, ...] = ()  # f 增强后的检索文本
    embeddings: tuple[Embedding, ...] = ()  # g 输出的向量
    indexed_chunk_ids: tuple[str, ...] = ()  # h 暂存或模拟登记的切片标识
    relations: tuple[Relation, ...] = ()  # i 关系及其证据
    simulated_result: SimulatedResult | None = None  # j 核验后的模拟摘要
    document_path: Path | None = None  # A 节点使用的本地 TXT 原件路径
    validated_text: str | None = None  # A 节点读出的 UTF-8 正文，供真实解析使用
    parsed_figures: tuple[FigureSource, ...] = ()  # 解析器提供的原图
    max_figures: int = 5  # 可处理的原图数量
    capture_figures: Callable[[], tuple[tuple[FigureDescription, ...], tuple[str, ...]]] | None = None  # 原图和说明
    warnings: tuple[str, ...] = ()  # 可降级加工告警
    require_ingest_access: Callable[[], None] | None = None  # 阶段内后续外部调用前复核
    graph_ready: bool = False  # 图谱已完成抽取与写入
    choose_graph_chunks: Callable[[tuple[Chunk, ...]], tuple[Chunk, ...]] | None = None  # 图谱抽取范围
    require_graph_access: Callable[[], None] | None = None  # 图谱外部调用前复核
    embedding_model_id: str | None = None  # BGE-M3 权重和词表版本
    metadata: DocumentMetadata = DocumentMetadata()  # 资料主体、报告期和类型
    structured_metadata: DocumentMetadata = DocumentMetadata()  # 原件字段
    source_name: str = ""  # JSON 原始报告名
    subject_embeddings: tuple[Embedding, ...] = ()  # 文档及内容主体
    indexes_verified: bool = False  # 单消费者已完成三路回读，发布前仍需复核权限
    replaces: str = ""  # 允许替换的发布任务
    parser: str = "auto"  # 上传选择的解析器
    mineru_root: Path | None = None  # 离线清单根目录
    parse_pdf_remote: Callable[[Path], "MineruResult"] | None = None  # 授权后调用的远程解析器
    published_result: PublishedResult | None = None  # J 节点确认的真实发布摘要


def demo_state() -> IngestState:
    """构造虚构年报的固定输入，供命令行调试和测试复用。"""
    return IngestState(
        task_id="demo-task",
        knowledge_base_id="demo-kb",
        document_id="demo-doc",
        filename="青禾银行-2025-年报样例.txt",
        sample_text="  青禾银行发行绿色债券。\n\n图：收入构成  ",
    )
