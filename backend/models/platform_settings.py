"""Platform settings SQL model - hot-reloaded without server restarts."""
import json
import secrets
from datetime import datetime, timezone
from . import db


def _utcnow_naive():
    return datetime.now(timezone.utc).replace(tzinfo=None)


DEFAULT_TERMS_VERSION = "2026-01"

DEFAULT_TERMS_CONTENT = """# 用户服务协议

**生效日期：2026 年 1 月 1 日**

欢迎使用「理想学 · 教师备课」（以下简称“本平台”）。本平台面向一线教师免费开放，致力于帮助教师减少课件排版耗时，把更多心力留给课堂与学生。请您在完成教师认证并使用本平台前，仔细阅读并充分理解本协议的全部内容。

## 一、服务内容与使用对象

1. 本平台为教学备课辅助工具，提供教案大纲梳理、逐页教学内容整理、板书与课件版面生成、参考资料解析、可编辑 PPTX/PDF/讲解视频导出等功能。
2. 本平台面向中小学、高校及合规教育机构的一线教学与教研人员免费开放。您需如实提交姓名、手机号、所在学校等基础信息完成教师认证。
3. 为保障公共算力资源公平、稳定运行，平台管理员可根据实际负载动态设置合理的每日备课与生图额度，并保留对异常批量调用行为进行限流或停用处理的权利。

## 二、账号注册、认证与安全

1. 您应确保提交的手机号码、教师姓名与学校信息真实、准确、完整；如信息发生变更，可在个人资料中及时更新。
2. 账号仅限您本人用于日常教学与教研备课，不得出借、转让、售卖或以自动化脚本方式滥用平台算力。
3. 如发现账号存在未经授权的使用，请立即修改密码或联系平台管理员冻结账号。

## 三、教学内容规范与知识产权

1. 您上传的教案、讲义、参考资料以及在本平台生成的课件内容，其知识产权归您本人或原合法权利人所有。
2. 您应保证所上传的参考教材、图片、文档不侵犯第三方著作权、肖像权或其他合法权益，且不包含违法违规、违背公序良俗或危害未成年人身心健康的内容。
3. 本平台作为技术服务提供方，不主动公开或向任何第三方分享您的私有课件与教学资料；您对最终用于课堂教学的课件内容负有审校责任。

## 四、服务变更、暂停与终止

1. 本平台作为公益免费备课服务，将尽合理努力保障服务持续可用，但因系统维护、升级或上游服务波动导致短暂中断的，将尽量提前说明。
2. 若您存在提供虚假认证信息、恶意刷取额度、传播违规内容等行为，平台管理员有权撤销您的使用授权或停用账号。

## 五、协议修订

平台有权根据业务与法律法规变化修订本协议，并在本页面公布最新版本。修订后您继续使用本平台服务，即视为接受更新后的协议条款。
"""

DEFAULT_PRIVACY_CONTENT = """# 个人信息与隐私保护政策

**生效日期：2026 年 1 月 1 日**

「理想学 · 教师备课」（以下简称“我们”）高度重视教师用户的个人信息与教学资料隐私保护。我们严格遵循《中华人民共和国个人信息保护法》《中华人民共和国网络安全法》《中华人民共和国数据安全法》等相关法律法规，制定本政策并向您清晰说明我们如何收集、使用、存储和保护您的信息。

## 一、我们收集的信息及用途

我们仅遵循“最小必要”原则收集完成教师认证与提供备课服务所必需的信息：

1. **教师认证与账号信息**：手机号码、教师姓名、所在学校、可选的学段/学科及头像。用于核验一线教师身份、提供安全登录（含短信验证码或密码校验）、管理独立工作空间及必要时的服务通知。
2. **教学备课数据**：您主动输入的课题、教案文本、上传的参考文档（PDF/Word/PPTX）、个人素材与风格模板，以及生成的课件与导出文件。仅用于完成您发起的课件制作与历史管理，实行严格的账号级数据隔离，其他用户无法访问您的私有资料。
3. **基础运行与安全日志**：登录时间、每日课件与生图调用计数、短信验证码发送记录及必要的安全风控日志，用于防止接口滥用、保障全体教师的正常使用体验。

## 二、信息存储与保护措施

1. **隔离与访问控制**：所有课件项目、参考文档、自定义模板及生成图片均与您的教师账号严格绑定，系统在接口层与文件访问层均执行归属核验。
2. **凭证加密与会话安全**：您的密码经加盐哈希不可逆存储，登录会话采用 `HttpOnly` 安全 Cookie 机制，防止脚本窃取。
3. **数据留存**：您的备课课件与资料将持续为您保存，您可随时在「我的课件」「素材库」中自行删除不需要的内容。

## 三、信息共享与第三方服务

1. 我们**绝不出售**您的任何个人信息或教学资料，也不会将您的手机号用于商业推销。
2. 仅在实现核心功能所必需的范围内调用基础云服务：
   - **短信验证服务**（如阿里云短信服务）：仅在您主动获取验证码时传输手机号码用于下发一次性验证码；
   - **模型推理与文档解析服务**：仅将您主动提交的教案文本与资料用于生成当次课件内容。

## 四、您的权利

您对自己的个人信息享有查阅、更正、删除以及注销账号的权利：
- 您可随时在顶部个人资料中修改姓名、学校、学段、学科、头像与登录密码；
- 您可随时删除自己创建的任意课件项目、参考文档与模板；
- 如需彻底注销账号及清除名下全部数据，请联系平台管理员处理，我们将在核实身份后及时完成清理。

## 五、未成年人保护说明

本平台面向具备完全民事行为能力的成年教师与教研人员开放，不面向未成年人提供注册服务。

## 六、政策更新与联系我们

如本政策发生重大变更，我们将在页面显著位置提示并更新版本号。如您对隐私保护有任何疑问或建议，可通过平台页脚公示的联系方式与管理员联系。
"""


# Default Alibaba Cloud SMS values when admin leaves fields blank
SMS_PROVIDER_DEFAULTS = {
    "aliyun_dysmsapi": {
        "endpoint": "dysmsapi.aliyuncs.com",
        "region_id": "cn-hangzhou",
        "sign_name": "阿里云短信测试",
        "template_code": "SMS_154950909",
        "template_param": '{"code":"${code}"}',
        "country_code": "86",
    },
    "aliyun_dypnsapi": {
        "endpoint": "dypnsapi.aliyuncs.com",
        "region_id": "cn-hangzhou",
        "sign_name": "速通互联验证码",
        "template_code": "100001",
        "template_param": '{"code":"##code##","min":"5"}',
        "country_code": "86",
    },
}


class PlatformSettings(db.Model):
    """Single-row SQL table storing all dynamic platform, brand, auth, quota & SMS configs."""

    __tablename__ = "platform_settings"

    id = db.Column(db.Integer, primary_key=True, default=1)

    # Brand & site presentation (hot-editable in Admin)
    brand_name = db.Column(db.String(120), nullable=False, default="理想学 · 教师备课")
    brand_subtitle = db.Column(
        db.String(255),
        nullable=False,
        default="把时间还给课堂，让每一节好课更从容",
    )
    brand_tagline = db.Column(
        db.String(255),
        nullable=False,
        default="专为一线教师免费开放的备课课件工作台",
    )
    brand_logo_url = db.Column(db.String(500), nullable=True)
    footer_copyright = db.Column(
        db.String(255), nullable=False, default="理想学 · 教师免费备课平台"
    )
    icp_number = db.Column(db.String(120), nullable=True)
    contact_info = db.Column(db.String(255), nullable=True)

    # Auth & onboarding policy
    allow_registration = db.Column(db.Boolean, nullable=False, default=True)
    # password_only | sms_only | sms_or_password
    auth_mode = db.Column(db.String(32), nullable=False, default="password_only")
    teacher_auto_approve = db.Column(db.Boolean, nullable=False, default=True)
    require_invite_code = db.Column(db.Boolean, nullable=False, default=False)

    # Quota defaults (0 means unlimited)
    default_daily_project_limit = db.Column(db.Integer, nullable=False, default=10)
    default_daily_image_limit = db.Column(db.Integer, nullable=False, default=80)
    default_total_project_limit = db.Column(db.Integer, nullable=False, default=0)

    # Alibaba Cloud SMS configuration
    sms_enabled = db.Column(db.Boolean, nullable=False, default=False)
    # aliyun_dypnsapi (default, system sign/template ready) | aliyun_dysmsapi
    sms_provider = db.Column(db.String(32), nullable=False, default="aliyun_dypnsapi")
    sms_access_key_id = db.Column(db.String(255), nullable=True)
    sms_access_key_secret = db.Column(db.String(255), nullable=True)
    sms_sign_name = db.Column(db.String(128), nullable=True)
    sms_template_code = db.Column(db.String(128), nullable=True)
    sms_template_param = db.Column(db.String(500), nullable=True)
    sms_endpoint = db.Column(db.String(255), nullable=True)
    sms_region_id = db.Column(db.String(64), nullable=True)
    sms_scheme_name = db.Column(db.String(128), nullable=True)
    sms_country_code = db.Column(db.String(16), nullable=True)
    sms_out_id = db.Column(db.String(128), nullable=True)
    sms_up_extend_code = db.Column(db.String(64), nullable=True)
    sms_extra_params_json = db.Column(db.Text, nullable=True)
    sms_code_ttl_seconds = db.Column(db.Integer, nullable=False, default=300)
    sms_cooldown_seconds = db.Column(db.Integer, nullable=False, default=60)
    sms_daily_limit_per_phone = db.Column(db.Integer, nullable=False, default=10)

    # Persistent JWT secret so restarts do not invalidate active sessions
    jwt_secret = db.Column(db.String(128), nullable=True)

    # Legal documents (editable in Admin)
    terms_version = db.Column(db.String(32), nullable=False, default=DEFAULT_TERMS_VERSION)
    terms_content = db.Column(db.Text, nullable=True)
    privacy_content = db.Column(db.Text, nullable=True)

    created_at = db.Column(db.DateTime, nullable=False, default=_utcnow_naive)
    updated_at = db.Column(
        db.DateTime, nullable=False, default=_utcnow_naive, onupdate=_utcnow_naive
    )

    @classmethod
    def get_settings(cls) -> "PlatformSettings":
        """Get or initialize the singleton PlatformSettings row."""
        row = db.session.get(cls, 1)
        if row is None:
            row = cls(
                id=1,
                jwt_secret=secrets.token_hex(32),
                terms_content=DEFAULT_TERMS_CONTENT,
                privacy_content=DEFAULT_PRIVACY_CONTENT,
            )
            db.session.add(row)
            db.session.commit()
        else:
            dirty = False
            if not row.jwt_secret:
                row.jwt_secret = secrets.token_hex(32)
                dirty = True
            if not row.terms_content:
                row.terms_content = DEFAULT_TERMS_CONTENT
                dirty = True
            if not row.privacy_content:
                row.privacy_content = DEFAULT_PRIVACY_CONTENT
                dirty = True
            if dirty:
                db.session.commit()
        return row

    def resolved_sms_config(self) -> dict:
        """Return effective SMS config with blank fields filled by provider defaults."""
        provider = self.sms_provider if self.sms_provider in SMS_PROVIDER_DEFAULTS else "aliyun_dysmsapi"
        defaults = SMS_PROVIDER_DEFAULTS[provider]
        extra = {}
        if self.sms_extra_params_json:
            try:
                parsed = json.loads(self.sms_extra_params_json)
                if isinstance(parsed, dict):
                    extra = parsed
            except (json.JSONDecodeError, TypeError):
                extra = {}
        return {
            "enabled": bool(self.sms_enabled),
            "provider": provider,
            "access_key_id": (self.sms_access_key_id or "").strip(),
            "access_key_secret": (self.sms_access_key_secret or "").strip(),
            "sign_name": (self.sms_sign_name or "").strip() or defaults["sign_name"],
            "template_code": (self.sms_template_code or "").strip() or defaults["template_code"],
            "template_param": (self.sms_template_param or "").strip() or defaults["template_param"],
            "endpoint": (self.sms_endpoint or "").strip() or defaults["endpoint"],
            "region_id": (self.sms_region_id or "").strip() or defaults["region_id"],
            "scheme_name": (self.sms_scheme_name or "").strip(),
            "country_code": (self.sms_country_code or "").strip() or defaults["country_code"],
            "out_id": (self.sms_out_id or "").strip(),
            "up_extend_code": (self.sms_up_extend_code or "").strip(),
            "extra_params": extra,
            "code_ttl_seconds": max(60, int(self.sms_code_ttl_seconds or 300)),
            "cooldown_seconds": max(15, int(self.sms_cooldown_seconds or 60)),
            "daily_limit_per_phone": max(1, int(self.sms_daily_limit_per_phone or 10)),
        }

    def effective_auth_mode(self) -> str:
        """Compute effective auth mode given sms_enabled status."""
        if not self.sms_enabled:
            return "password_only"
        if self.auth_mode in ("sms_only", "sms_or_password", "password_only"):
            return self.auth_mode
        return "sms_or_password"

    def to_public_dict(self) -> dict:
        """Non-sensitive bootstrap config exposed to unauthenticated visitors."""
        return {
            "brand_name": self.brand_name,
            "brand_subtitle": self.brand_subtitle,
            "brand_tagline": self.brand_tagline,
            "brand_logo_url": self.brand_logo_url,
            "footer_copyright": self.footer_copyright,
            "icp_number": self.icp_number or "",
            "contact_info": self.contact_info or "",
            "allow_registration": bool(self.allow_registration),
            "sms_enabled": bool(self.sms_enabled),
            "auth_mode": self.effective_auth_mode(),
            "teacher_auto_approve": bool(self.teacher_auto_approve),
            "require_invite_code": bool(self.require_invite_code),
            "terms_version": self.terms_version or DEFAULT_TERMS_VERSION,
        }

    def to_admin_dict(self) -> dict:
        """Full admin configuration with secrets masked."""
        provider = self.sms_provider if self.sms_provider in SMS_PROVIDER_DEFAULTS else "aliyun_dysmsapi"
        defaults = SMS_PROVIDER_DEFAULTS[provider]
        return {
            "brand_name": self.brand_name,
            "brand_subtitle": self.brand_subtitle,
            "brand_tagline": self.brand_tagline,
            "brand_logo_url": self.brand_logo_url,
            "footer_copyright": self.footer_copyright,
            "icp_number": self.icp_number or "",
            "contact_info": self.contact_info or "",
            "allow_registration": bool(self.allow_registration),
            "auth_mode": self.auth_mode or "password_only",
            "effective_auth_mode": self.effective_auth_mode(),
            "teacher_auto_approve": bool(self.teacher_auto_approve),
            "require_invite_code": bool(self.require_invite_code),
            "default_daily_project_limit": self.default_daily_project_limit,
            "default_daily_image_limit": self.default_daily_image_limit,
            "default_total_project_limit": self.default_total_project_limit,
            "sms_enabled": bool(self.sms_enabled),
            "sms_provider": provider,
            "sms_access_key_id": self.sms_access_key_id or "",
            "sms_access_key_secret_configured": bool(self.sms_access_key_secret),
            "sms_access_key_secret_length": len(self.sms_access_key_secret or ""),
            "sms_sign_name": self.sms_sign_name or "",
            "sms_template_code": self.sms_template_code or "",
            "sms_template_param": self.sms_template_param or "",
            "sms_endpoint": self.sms_endpoint or "",
            "sms_region_id": self.sms_region_id or "",
            "sms_scheme_name": self.sms_scheme_name or "",
            "sms_country_code": self.sms_country_code or "",
            "sms_out_id": self.sms_out_id or "",
            "sms_up_extend_code": self.sms_up_extend_code or "",
            "sms_extra_params_json": self.sms_extra_params_json or "",
            "sms_code_ttl_seconds": self.sms_code_ttl_seconds,
            "sms_cooldown_seconds": self.sms_cooldown_seconds,
            "sms_daily_limit_per_phone": self.sms_daily_limit_per_phone,
            "sms_defaults": defaults,
            "sms_all_defaults": SMS_PROVIDER_DEFAULTS,
            "terms_version": self.terms_version or DEFAULT_TERMS_VERSION,
            "terms_content": self.terms_content or DEFAULT_TERMS_CONTENT,
            "privacy_content": self.privacy_content or DEFAULT_PRIVACY_CONTENT,
            "updated_at": self.updated_at.isoformat() + "Z" if self.updated_at else None,
        }
