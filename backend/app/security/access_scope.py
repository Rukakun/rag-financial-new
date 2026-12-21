"""以当前角色、组和资料状态计算每次访问的允许范围。"""

from dataclasses import dataclass
from typing import Literal

from app.repositories.accounts import Account
from app.repositories.permissions import DocumentRule, Permissions, Subject

Action = Literal["read", "manage"]


class ScopeDenied(Exception):
    """所选库或资料不存在或不可见。"""


@dataclass(frozen=True)
class AccessScope:
    """仅在本次请求内传递的服务端范围。"""

    user_id: str  # 当前用户 ID
    action: Action  # 读或管理
    kb_ids: tuple[str, ...]  # 本次请求的全部库
    document_ids: dict[str, frozenset[str]]  # 按库分组的文档白名单


def calculate_scope(permissions: Permissions, user: Account, action: Action,
                    kb_ids: tuple[str, ...]) -> AccessScope:
    """混选任何无权库时拒绝整次请求，空文档范围继续保持显式。"""
    if not kb_ids or len(set(kb_ids)) != len(kb_ids) or not user.enabled:
        raise ScopeDenied
    subjects = permissions.active_subjects(user)
    visible = {
        kb_id: visible_documents(permissions, user, subjects, action, kb_id)
        for kb_id in kb_ids
    }
    return AccessScope(user.id, action, kb_ids, visible)


def visible_documents(permissions: Permissions, user: Account, subjects: frozenset[Subject],
                      action: Action, kb_id: str) -> frozenset[str]:
    """先检查库，再应用文档规则。"""
    docs = permissions.ready_docs(kb_id)
    if not permissions.library_exists(kb_id, has_docs=bool(docs)):
        raise ScopeDenied
    if user.role == "system_admin":
        return frozenset(docs)
    check_library_grants(permissions, user, subjects, action, kb_id)
    rules = permissions.read_rules(kb_id, docs)
    return frozenset(doc for doc in docs if _can_read_document(rules.get(doc), subjects))


def check_library_grants(permissions: Permissions, user: Account, subjects: frozenset[Subject],
                  action: Action, kb_id: str) -> None:
    """组或个人管理授权仍受角色限制。"""
    if action == "manage" and user.role != "knowledge_admin":
        raise ScopeDenied
    for grant in permissions.read_grants(kb_id):
        subject = Subject(subject_type=grant.subject_type, subject_id=grant.subject_id)
        if subject in subjects and (action == "read" or grant.level == "manage"):
            return
    raise ScopeDenied


def _can_read_document(rule: DocumentRule | None, subjects: frozenset[Subject]) -> bool:
    """限制名单只收紧一个已经允许的库。"""
    return rule is None or rule.mode == "inherit" or bool(subjects.intersection(rule.subjects))
