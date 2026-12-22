"""为同一切片在 Milvus 构建 Dense、Sparse 与内置 BM25。"""

from re import sub

from pymilvus import DataType, Function, FunctionType


FIELDS = {"dense": "vector", "sparse": "learned_sparse", "bm25": "bm25_sparse"}
METRICS = {"dense": "COSINE", "sparse": "IP", "bm25": "BM25"}


def create(vectors, name: str, dimension: int, timeout: float):
    schema = vectors.create_schema(auto_id=False, enable_dynamic_field=False)
    schema.add_field("id", DataType.INT64, is_primary=True)
    schema.add_field("chunk_id", DataType.VARCHAR, max_length=2048)
    schema.add_field("vector", DataType.FLOAT_VECTOR, dim=dimension)
    schema.add_field("learned_sparse", DataType.SPARSE_FLOAT_VECTOR)
    schema.add_field("bm25_text", DataType.VARCHAR, max_length=40000, enable_analyzer=True)
    schema.add_field("bm25_sparse", DataType.SPARSE_FLOAT_VECTOR)
    schema.add_function(Function(name="full_text", function_type=FunctionType.BM25,
                                 input_field_names=["bm25_text"], output_field_names=["bm25_sparse"]))
    indexes = vectors.prepare_index_params()
    indexes.add_index(field_name="vector", index_type="AUTOINDEX", metric_type="COSINE")
    for channel in ("sparse", "bm25"):
        indexes.add_index(field_name=FIELDS[channel], index_type="SPARSE_INVERTED_INDEX",
                          metric_type=METRICS[channel], params={"inverted_index_algo": "DAAT_MAXSCORE"})
    vectors.create_collection(name, schema=schema, index_params=indexes,
                              consistency_level="Strong", timeout=timeout)


def lexemes(text: str) -> str:
    """保留拉丁单词，给连续中文字符加空格以供内置 analyzer 分词。"""
    return sub(r"([\u3400-\u9fff])", r" \1 ", text)


def search(vectors, name: str, channel: str, query, timeout: float, limit: int = 5):
    """单通道搜索，供核验及后续召回节点使用。"""
    if channel == "bm25":
        query = lexemes(query)
    [hits] = vectors.search(name, data=[query], anns_field=FIELDS[channel], limit=limit,
                            output_fields=["chunk_id"], consistency_level="Strong", timeout=timeout,
                            search_params={"metric_type": METRICS[channel]})
    return hits
