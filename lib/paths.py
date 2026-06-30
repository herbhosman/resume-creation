"""Canonical paths for resume-creation (repo root = parent of lib/)."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Resume pipeline
RESUME_DIR = ROOT / "resume"
SOURCE_DIR = RESUME_DIR / "source"
TEMPLATES_DIR = RESUME_DIR / "templates"
GENERATORS_DIR = RESUME_DIR / "generators"
EXPORTS_DIR = RESUME_DIR / "exports"
FONTS_DIR = ROOT / "fonts"

SOURCE_RESUME_JSON = SOURCE_DIR / "resume.json"
AEM_TEMPLATE_DIR = TEMPLATES_DIR / "aem-general"
ULTIPRO_TEMPLATE_DIR = TEMPLATES_DIR / "_ultipro-template"

# User config (gitignored)
CONFIG_DIR = ROOT / "config"
APPLICANT_PROFILE = CONFIG_DIR / "applicant-profile.json"
GOOGLE_CREDENTIALS = CONFIG_DIR / "google-service-account.json"

# Apply automation
APPLY_DIR = ROOT / "apply"
LINKEDIN_DIR = APPLY_DIR / "linkedin"
ATS_DIR = APPLY_DIR / "ats"
BROWSER_DIR = APPLY_DIR / "browser"
TRACKING_DIR = APPLY_DIR / "tracking"

SCRIPTS_DIR = ROOT / "scripts"
DOCS_DIR = ROOT / "docs"
DEPLOY_DIR = ROOT / "deploy"

# Legacy fallbacks (pre-reorg local files)
LEGACY_APPLICANT_PROFILE = ROOT / "applicant-profile.json"
LEGACY_EXPORTS = RESUME_DIR / "job-exports"
LEGACY_AEM_TEMPLATE = LEGACY_EXPORTS / "aem-general"


def resolve_exports_dir() -> Path:
    """Per-job export folders (resume.json, PDFs, cover letters)."""
    if EXPORTS_DIR.is_dir() and any(EXPORTS_DIR.iterdir()):
        return EXPORTS_DIR
    if LEGACY_EXPORTS.is_dir():
        return LEGACY_EXPORTS
    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
    return EXPORTS_DIR


def resolve_aem_template() -> Path:
    if AEM_TEMPLATE_DIR.is_dir():
        return AEM_TEMPLATE_DIR
    if LEGACY_AEM_TEMPLATE.is_dir():
        return LEGACY_AEM_TEMPLATE
    return AEM_TEMPLATE_DIR


def resolve_applicant_profile() -> Path:
    if APPLICANT_PROFILE.is_file():
        return APPLICANT_PROFILE
    if LEGACY_APPLICANT_PROFILE.is_file():
        return LEGACY_APPLICANT_PROFILE
    return APPLICANT_PROFILE


def ensure_config_dir() -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
