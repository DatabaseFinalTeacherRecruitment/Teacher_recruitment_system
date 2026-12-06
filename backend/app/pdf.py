"""書面履歷表 PDF（計畫書 1.1.5：匯出書面格式供存檔、列印）。

每位考生一頁起：基本資料（含大頭照）、學歷、師資職前教育、教師證書、服務經歷；
指定場次時，內容是「報名當下鎖定」的履歷，並附報考科別與利益衝突申報。
"""
from __future__ import annotations

import io
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import psycopg
from fastapi import HTTPException
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer,
                                Table, TableStyle)

from . import history
from .config import PHOTO_DIR

# 中文字型：優先內嵌系統的 TrueType 字型；都找不到時改用 PDF 內建的繁體中文字型
_FONT_CANDIDATES = [
    ("C:/Windows/Fonts/msjh.ttc", 0),
    ("C:/Windows/Fonts/mingliu.ttc", 0),
    ("/usr/share/fonts/truetype/arphic/uming.ttc", 0),
    ("/Library/Fonts/Arial Unicode.ttf", None),
]
_font_name: str | None = None


def _font() -> str:
    global _font_name
    if _font_name:
        return _font_name
    for path, index in _FONT_CANDIDATES:
        if Path(path).exists():
            try:
                kw = {"subfontIndex": index} if index is not None else {}
                pdfmetrics.registerFont(TTFont("ResumeFont", path, **kw))
                _font_name = "ResumeFont"
                return _font_name
            except Exception:  # 字型格式不支援就試下一個
                continue
    pdfmetrics.registerFont(UnicodeCIDFont("MSung-Light"))
    _font_name = "MSung-Light"
    return _font_name


def _fmt(v) -> str:
    if v is None or v == "":
        return "—"
    if isinstance(v, bool):
        return "是" if v else "否"
    if isinstance(v, Decimal):
        return format(v.normalize(), "f")
    if isinstance(v, datetime):
        return v.strftime("%Y-%m-%d %H:%M")
    return str(v)


# ---------------- 取資料 ----------------
def resume_data(cur: psycopg.Cursor, candidate_id: str, session_id: str | None = None) -> dict:
    """session_id=None：最新履歷；指定場次：該場次報名當下鎖定的履歷。"""
    cur.execute("SELECT subject_id, subject_name FROM subject")
    names = {r["subject_id"]: r["subject_name"] for r in cur.fetchall()}
    if session_id is None:
        resume = history.current_resume(cur, candidate_id)
        if resume["profile"] is None:
            raise HTTPException(404, f"找不到考生 {candidate_id} 的履歷")
        return {"resume": resume, "application": None, "coi": [], "names": names,
                "title": "個人履歷表（最新版本）"}
    cur.execute(
        """SELECT a.*, s.session_name, sb.subject_name FROM exam_application a
           JOIN exam_session s USING (session_id) JOIN subject sb ON sb.subject_id = a.subject_id
           WHERE a.candidate_id = %s AND a.session_id = %s""",
        (candidate_id, session_id),
    )
    app = cur.fetchone()
    if app is None:
        raise HTTPException(404, f"考生 {candidate_id} 沒有報名場次 {session_id}")
    cur.execute("SELECT stakeholder_name, relationship FROM application_coi_declaration "
                "WHERE application_id = %s ORDER BY stakeholder_name", (app["application_id"],))
    coi = cur.fetchall()
    resume = history.resume_snapshot(cur, candidate_id, app["profile_version"], app["applied_at"])
    return {"resume": resume, "application": app, "coi": coi, "names": names,
            "title": f"{app['session_name']}　報名履歷表"}


# ---------------- 排版 ----------------
def _styles():
    f = _font()
    base = ParagraphStyle("base", fontName=f, fontSize=10, leading=14)
    return {
        "base": base,
        "small": ParagraphStyle("small", parent=base, fontSize=8.5, leading=11, textColor=colors.HexColor("#555555")),
        "title": ParagraphStyle("title", parent=base, fontSize=16, leading=22, spaceAfter=2),
        "h2": ParagraphStyle("h2", parent=base, fontSize=11.5, leading=16, spaceBefore=8, spaceAfter=3,
                             textColor=colors.HexColor("#2f4858")),
    }


def _grid(data, widths, header=True):
    t = Table(data, colWidths=widths, repeatRows=1 if header else 0)
    style = [
        ("FONTNAME", (0, 0), (-1, -1), _font()),
        ("FONTSIZE", (0, 0), (-1, -1), 9.5),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#9a9a9a")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]
    if header:
        style.append(("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8edf0")))
    t.setStyle(TableStyle(style))
    return t


def _section(st, title, head, rows, widths, empty="（無）"):
    p = lambda v: Paragraph(_fmt(v), st["base"])  # noqa: E731
    out = [Paragraph(title, st["h2"])]
    if not rows:
        out.append(Paragraph(empty, st["base"]))
        return out
    out.append(_grid([[p(h) for h in head]] + [[p(v) for v in r] for r in rows], widths))
    return out


def _photo(profile) -> Image | Paragraph:
    path = PHOTO_DIR.parent / (profile.get("photo_url") or "")
    if profile.get("photo_url") and path.is_file():
        try:
            img = Image(str(path))
            ratio = img.imageHeight / img.imageWidth if img.imageWidth else 1.3
            img.drawWidth, img.drawHeight = 30 * mm, 30 * mm * ratio
            return img
        except Exception:
            pass
    return Paragraph("（無照片）", _styles()["small"])


def _story(item: dict, st) -> list:
    r, app, names = item["resume"], item["application"], item["names"]
    p, cid = r["profile"], r["candidate_id"]
    para = lambda v: Paragraph(_fmt(v), st["base"])  # noqa: E731
    sub = lambda s: f"{names.get(s, s)}（{s}）" if s else "—"  # noqa: E731

    story = [Paragraph(item["title"], st["title"])]
    if app:
        story.append(Paragraph(
            f"報名序號 {app['application_id']}　報名時間 {_fmt(app['applied_at'])}　"
            f"履歷鎖定為第 {app['profile_version']} 版個資與當時有效的學經歷", st["small"]))
    else:
        story.append(Paragraph(f"個資第 {p['version']} 版（{_fmt(p['updated_at'])} 更新）", st["small"]))
    story.append(Spacer(1, 4 * mm))

    basic = [
        ("姓名", p["last_name"] + p["first_name"], "身分證字號", cid),
        ("性別", p["gender"], "出生日期", p["birth_date"]),
        ("兵役狀況", p["military_status"], "聯絡電話", p["phone_number"]),
        ("Email", p["email"], "實習學校", p["internship_school"]),
        ("通訊地址", p["contact_address"], None, None),
        ("戶籍地址", p["permanent_address"], None, None),
    ]
    rows, spans = [], []
    for i, (k1, v1, k2, v2) in enumerate(basic):
        if k2 is None:
            rows.append([para(k1), para(v1), "", ""])
            spans.append(("SPAN", (1, i), (3, i)))
        else:
            rows.append([para(k1), para(v1), para(k2), para(v2)])
    info = Table(rows, colWidths=[20 * mm, 47 * mm, 22 * mm, 45 * mm])
    info.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), _font()),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#9a9a9a")),
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f2f2f2")),
        ("BACKGROUND", (2, 0), (2, 3), colors.HexColor("#f2f2f2")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), *spans,
    ]))
    head = Table([[info, _photo(p)]], colWidths=[136 * mm, 38 * mm])
    head.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("ALIGN", (1, 0), (1, 0), "CENTER"),
                              ("LEFTPADDING", (0, 0), (0, 0), 0)]))
    story.append(head)

    if app:
        story += _section(st, "報考資訊", ["場次", "報考科別", "繳費", "准考證號碼"],
                          [[app["session_name"], sub(app["subject_id"]), "已繳費" if app["is_paid"] else "未繳費",
                            app["ticket_number"]]], [62 * mm, 40 * mm, 24 * mm, 48 * mm])
    story += _section(st, "學歷", ["學位", "學校", "系所", "狀態", "畢業年月"],
                      [[e["degree_level"], e["school_name"], e["major_department"], e["edu_status"],
                        e["graduation_year_month"]] for e in r["education"]],
                      [18 * mm, 52 * mm, 56 * mm, 20 * mm, 28 * mm])
    story += _section(st, "師資職前教育證明", ["證明書字號", "培育學校", "科別", "教育學分", "專門學分", "特教學分"],
                      [[c["cert_number"], c["program_school"], sub(c["subject_id"]), c["te_credits"],
                        c["subject_credits"], "有" if c["has_special_edu_credits"] else "無"] for c in r["cte"]],
                      [52 * mm, 38 * mm, 28 * mm, 19 * mm, 19 * mm, 18 * mm])
    story += _section(st, "教師證書", ["證書字號", "科別", "發證日期"],
                      [[c["certificate_number"], sub(c["subject_id"]), c["issue_date"]] for c in r["certificates"]],
                      [86 * mm, 50 * mm, 38 * mm])
    story += _section(st, "學校服務經歷", ["學校", "職稱", "起始日", "終止日"],
                      [[x["school_name"], x["job_title"], x["start_date"], x["end_date"] or "至今"]
                       for x in r["experience"]], [70 * mm, 40 * mm, 32 * mm, 32 * mm])
    if app:
        story += _section(st, "利益衝突迴避申報", ["本校關係人", "關係"],
                          [[c["stakeholder_name"], c["relationship"]] for c in item["coi"]],
                          [87 * mm, 87 * mm], empty="無應迴避之關係人")
        story.append(Spacer(1, 10 * mm))
        story.append(KeepTogether([Paragraph("考生簽名：＿＿＿＿＿＿＿＿＿＿　　試務人員核章：＿＿＿＿＿＿＿＿＿＿",
                                             st["base"])]))
    return story


def build_pdf(items: list[dict], school_name: str = "") -> bytes:
    st = _styles()
    buf = io.BytesIO()
    exported = datetime.now().strftime("%Y-%m-%d %H:%M")

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont(_font(), 8)
        canvas.setFillColor(colors.HexColor("#777777"))
        canvas.drawString(18 * mm, 10 * mm, f"{school_name} 教師甄選系統　匯出時間 {exported}")
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"第 {doc.page} 頁")
        canvas.restoreState()

    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=16 * mm, bottomMargin=18 * mm, title="履歷表", author=school_name)
    story = []
    for i, item in enumerate(items):
        if i:
            story.append(PageBreak())
        story += _story(item, st)
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()
