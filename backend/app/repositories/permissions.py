"""读取已发布文档以及账号、组的授权规则。"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.repositories.accounts import Account

Level = Literal["read", "manage"]


class Subject(BaseModel):
    """用户或当前存在的组。"""

    model_config = ConfigDict(extra="forbid", frozen=True)
    subject_type: Literal["user", "group"]  # 主体类别
    subject_id: str = Field(min_length=1, max_length=128)  # 主体 ID


class Grant(Subject):
    """库级授权。"""

    level: Level  # 读或管理


class DocumentRule(BaseModel):
    """文档继承或收紧访问权限。"""

    model_config = ConfigDict(extra="forbid")
    mode: Literal["inherit", "restricted"] = "inherit"  # 默认继承库权限
    subjects: list[Subject] = Field(default_factory=list, max_length=200)  # 允许名单


class Permissions:
    """以库和文档的服务端归属为准。"""

    def __init__(self, db):
        self.groups = db.rag_demo_groups
        self.users = db.rag_demo_users
        self.grants = db.rag_demo_knowledge_base_grants
        self.rules = db.rag_demo_document_permissions
        self.libraries = db.rag_demo_knowledge_bases
        self.deletions = db.rag_demo_deletions
        self.publications = db.rag_demo_txt_publications

    def active_subjects(self, user: Account) -> frozenset[Subject]:
        """删除的组即使还在账号字段中，也不再参与授权。"""
        groups = self.groups.find({"_id": {"$in": user.group_ids}}, {"_id": 1})
        subjects = [Subject(subject_type="group", subject_id=row["_id"]) for row in groups]
        return frozenset((Subject(subject_type="user", subject_id=user.id), *subjects))

    def subjects_exist(self, subjects: list[Subject]) -> bool:
        """拒绝重复主体与未知账号或组。"""
        unique = {(item.subject_type, item.subject_id) for item in subjects}
        if len(unique) != len(subjects):
            return False
        for kind, collection in (("user", self.users), ("group", self.groups)):
            ids = [identifier for kind_value, identifier in unique if kind_value == kind]
            if collection.count_documents({"_id": {"$in": ids}}) != len(ids):
                return False
        return True

    def library_exists(self, kb_id: str, *, has_docs: bool = False) -> bool:
        row = self.libraries.find_one({"_id": kb_id}, {"deleting": 1})
        return not row.get("deleting", False) if row else has_docs or bool(self.ready_docs(kb_id))

    def ready_docs(self, kb_id: str) -> tuple[str, ...]:
        """以 READY 发布记录获取当前演示库的文档 ID。"""
        query = {"knowledge_base_id": kb_id, "status": "READY"}
        removed = set(self.deletions.distinct("document_id", {"knowledge_base_id": kb_id}))
        return tuple(doc for doc in self.publications.distinct("document_id", query) if doc not in removed)

    def read_grants(self, kb_id: str) -> list[Grant]:
        """读取某个库的显式授权。"""
        row = self.grants.find_one({"_id": kb_id})
        return [Grant.model_validate(item) for item in row["items"]] if row else []

    def read_rules(self, kb_id: str, docs: tuple[str, ...]) -> dict[str, DocumentRule]:
        """批量读取已指定文档的限制规则。"""
        rows = self.rules.find({"_id.kb": kb_id, "_id.doc": {"$in": list(docs)}})
        return {row["_id"]["doc"]: DocumentRule.model_validate(row["rule"]) for row in rows}
