"""麦麦聊天流准入（Chat Guard）。

在入站消息进入主链之前按名单决定「放行 / 丢弃」，补上 SnowLuma 适配器没有的
「私聊 / 群聊 白名单 · 黑名单」能力。

挂点：`chat.receive.before_process`（宿主声明 allow_abort=True），
返回 action="abort" 即让宿主直接丢弃该条消息，不会进入处理、回复与入库。

默认语义（重要）：
  * 两个名单区默认 `mode = "blacklist"` 且 `targets = []`
    → 黑名单为空 = 谁都不拦 = 默认全开放。这是刻意选的默认值：
      机器人存在的意义是尽量能接住深夜找它说话的人，而不是先设一道门。
  * 想收紧就填名单；想只服务少数人就把 mode 改成 "whitelist"。

局限：被丢弃的消息不会入库，也不会有任何回复或提示。
如果需要「入库但不回」，那是另一个挂点（chat.receive.after_process 之后的回复闸），
本插件不承担。
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Literal, Optional

from maibot_sdk import Field, HookHandler, MaiBotPlugin, PluginConfigBase
from maibot_sdk.types import HookMode

_ID_RE = re.compile(r"\d{4,}")


def _normalize_id(value: Any) -> str:
    """把 qq:123 / u123 / 123 / " 123 " 统一成纯数字字符串。"""

    text = str(value or "").strip()
    if not text:
        return ""
    matched = _ID_RE.search(text)
    return matched.group(0) if matched else text


def _normalize_ids(values: Any) -> set[str]:
    """把名单标准化成集合；支持列表或逗号/换行分隔的字符串。"""

    if values is None:
        return set()
    if isinstance(values, str):
        raw = re.split(r"[,，\s]+", values)
    elif isinstance(values, (list, tuple, set)):
        raw = []
        for item in values:
            raw.extend(re.split(r"[,，\s]+", str(item or "")))
    else:
        raw = [str(values)]
    return {norm for norm in (_normalize_id(item) for item in raw) if norm}


class PluginSection(PluginConfigBase):
    __ui_label__ = "插件"
    __ui_icon__ = "shield"
    __ui_order__ = 0

    enabled: bool = Field(default=True, description="是否启用聊天流准入。")
    config_version: str = Field(default="1.0.0", description="配置版本。")


class PrivateSection(PluginConfigBase):
    __ui_label__ = "私聊准入"
    __ui_order__ = 1

    enabled: bool = Field(default=True, description="是否对私聊生效。")
    mode: Literal["blacklist", "whitelist"] = Field(
        default="blacklist",
        description="blacklist：名单内拦截、其余放行（默认，等于全开放）；whitelist：只放行名单内。",
    )
    targets: List[str] = Field(default_factory=list, description="名单内的 QQ 号。")


class GroupSection(PluginConfigBase):
    __ui_label__ = "群聊准入"
    __ui_order__ = 2

    enabled: bool = Field(default=True, description="是否对群聊生效。")
    mode: Literal["blacklist", "whitelist"] = Field(
        default="blacklist",
        description="blacklist：名单内拦截、其余放行；whitelist：只放行名单内的群。",
    )
    targets: List[str] = Field(default_factory=list, description="名单内的群号。")


class AdGuardSection(PluginConfigBase):
    __ui_label__ = "广告正则"
    __ui_order__ = 3

    enabled: bool = Field(default=False, description="是否启用正则拦截；默认关闭。")
    mode: Literal["blacklist", "whitelist"] = Field(
        default="blacklist",
        description="blacklist：命中即丢弃；whitelist：只有命中的才放行。",
    )
    patterns: List[str] = Field(
        default_factory=list,
        description="正则表达式列表；对消息纯文本（无纯文本时取原始文本段）匹配，忽略大小写。",
    )


class ChatGuardConfig(PluginConfigBase):
    __ui_label__ = "聊天流准入"
    __ui_order__ = 0

    plugin: PluginSection = Field(default_factory=PluginSection)
    private: PrivateSection = Field(default_factory=PrivateSection)
    group: GroupSection = Field(default_factory=GroupSection)
    ad_guard: AdGuardSection = Field(default_factory=AdGuardSection)


class ChatGuardPlugin(MaiBotPlugin):
    """按名单拦截入站消息。"""

    config_model = ChatGuardConfig

    async def on_load(self) -> None:
        cfg = self.config
        self.ctx.logger.info(
            "聊天流准入已加载：私聊 %s(%d) / 群聊 %s(%d) / 广告正则 %s",
            cfg.private.mode,
            len(_normalize_ids(cfg.private.targets)),
            cfg.group.mode,
            len(_normalize_ids(cfg.group.targets)),
            "开启" if cfg.ad_guard.enabled else "关闭",
        )

    async def on_unload(self) -> None:
        self.ctx.logger.info("聊天流准入已卸载")

    async def on_config_update(self, scope: str, config_data: dict, version: str) -> None:
        """配置热重载：重新解析本插件配置段。"""

        if str(scope or "").strip().lower() not in ("plugin", ""):
            return
        try:
            self._plugin_config_instance = self.config_model.model_validate(config_data or {})
        except Exception as exc:  # noqa: BLE001
            self.ctx.logger.warning("聊天流准入配置解析失败，保持旧配置：%s", exc)
            return
        cfg = self._plugin_config_instance
        self.ctx.logger.info(
            "聊天流准入配置已更新（version=%s）：私聊 %s(%d) / 群聊 %s(%d)",
            version,
            cfg.private.mode,
            len(_normalize_ids(cfg.private.targets)),
            cfg.group.mode,
            len(_normalize_ids(cfg.group.targets)),
        )

    # ------------------------------------------------------------------ 内部

    @staticmethod
    def _extract_scope(message: Dict[str, Any]) -> tuple[str, str, str]:
        """返回 (scope, user_id, group_id)。"""

        info = message.get("message_info") or {}
        user_info = info.get("user_info") or {}
        group_info = info.get("group_info") or {}
        user_id = _normalize_id(user_info.get("user_id"))
        group_id = _normalize_id(group_info.get("group_id")) if group_info else ""
        scope = "group" if group_id else "private"
        return scope, user_id, group_id

    @staticmethod
    def _extract_text(message: Dict[str, Any]) -> str:
        """取消息纯文本；优先 processed_plain_text，退回原始文本段。"""

        text = message.get("processed_plain_text")
        if isinstance(text, str) and text.strip():
            return text
        parts: List[str] = []
        raw = message.get("raw_message") or {}
        for seg in raw.get("message") or []:
            if not isinstance(seg, dict):
                continue
            if seg.get("type") == "text":
                data = seg.get("data") or {}
                value = data.get("text")
                if isinstance(value, str):
                    parts.append(value)
        return "".join(parts)

    def _decide(self, scope: str, user_id: str, group_id: str, text: str) -> Optional[str]:
        """返回拦截原因；None 表示放行。"""

        cfg = self.config

        if scope == "private" and cfg.private.enabled:
            targets = _normalize_ids(cfg.private.targets)
            hit = user_id in targets
            if cfg.private.mode == "blacklist" and hit:
                return f"私聊黑名单命中 {user_id}"
            if cfg.private.mode == "whitelist" and not hit:
                return f"私聊白名单未命中 {user_id or '(空)'}"

        if scope == "group" and cfg.group.enabled:
            targets = _normalize_ids(cfg.group.targets)
            hit = group_id in targets
            if cfg.group.mode == "blacklist" and hit:
                return f"群聊黑名单命中 {group_id}"
            if cfg.group.mode == "whitelist" and not hit:
                return f"群聊白名单未命中 {group_id or '(空)'}"

        if cfg.ad_guard.enabled and cfg.ad_guard.patterns:
            for pattern in cfg.ad_guard.patterns:
                raw_pattern = str(pattern or "").strip()
                if not raw_pattern:
                    continue
                try:
                    matched = re.search(raw_pattern, text or "", re.IGNORECASE) is not None
                except re.error:
                    continue
                if cfg.ad_guard.mode == "blacklist" and matched:
                    return f"广告正则命中 {raw_pattern}"
                if cfg.ad_guard.mode == "whitelist" and not matched:
                    return f"广告白名单未命中 {raw_pattern}"

        return None

    # ------------------------------------------------------------------ Hook

    @HookHandler("chat.receive.before_process", name="chat_guard", mode=HookMode.BLOCKING)
    async def guard_incoming(self, message: Optional[Dict[str, Any]] = None, **kwargs: Any) -> Dict[str, Any]:
        """入站消息放行或丢弃。"""

        if not self.config.plugin.enabled:
            return {"action": "continue"}
        if not isinstance(message, dict):
            return {"action": "continue"}
        # 戳一戳、撤回、禁言等通知事件不参与准入判断
        if message.get("is_notify"):
            return {"action": "continue"}

        scope, user_id, group_id = self._extract_scope(message)
        if not user_id and not group_id:
            return {"action": "continue"}

        reason = self._decide(scope, user_id, group_id, self._extract_text(message))
        if reason is None:
            return {"action": "continue"}

        self.ctx.logger.info("聊天流准入拦截：%s（message_id=%s）", reason, message.get("message_id"))
        return {"action": "abort", "custom_result": {"reason": reason}}


def create_plugin() -> ChatGuardPlugin:
    return ChatGuardPlugin()
