#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
경쟁사 가격 비교 분석 리포트 생성기
사용법: python analyze.py
출력: report.html
"""

import pandas as pd
import json
import os
from datetime import datetime
from pathlib import Path
from collections import Counter

# OpenAI 선택적 사용
OPENAI_AVAILABLE = False
OPENAI_KEY = ""

try:
    from dotenv import load_dotenv
    load_dotenv()
    from openai import OpenAI
    OPENAI_KEY = os.getenv("OPENAI_API_KEY", "")
    OPENAI_AVAILABLE = bool(OPENAI_KEY and OPENAI_KEY != "your-openai-api-key-here")
except ImportError:
    pass


def load_csv(path: str) -> pd.DataFrame:
    """CSV 파일 로드 (다양한 인코딩 자동 처리)"""
    encodings = ["utf-8-sig", "cp949", "utf-8", "euc-kr"]
    for enc in encodings:
        try:
            df = pd.read_csv(path, skiprows=1, encoding=enc)
        except Exception:
            continue
        # print 는 try 블록 바깥에서 호출 (콘솔 인코딩 오류 방지)
        try:
            print(f"CSV 로드 완료 (인코딩: {enc}, 총 {len(df)}행)")
        except Exception:
            pass
        return df
    raise ValueError(f"CSV 파일을 읽을 수 없습니다: {path}")


def analyze(df: pd.DataFrame) -> dict:
    """핵심 지표 분석"""
    df.columns = df.columns.str.strip()

    # 숫자형 변환
    num_cols = ["당사단가(USD)", "경쟁A단가", "경쟁B단가", "경쟁C단가",
                "업계평균", "MOQ", "납기(일)", "보증(년)", "클레임률(%)"]
    for col in num_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    total = len(df)

    # 포지션 분포
    pos_counts = df["당사포지션"].value_counts().to_dict()
    pos_pcts = {k: round(v / total * 100, 1) for k, v in pos_counts.items()}

    # 경쟁사 최저/최고가 계산
    df["최저경쟁가"] = df[["경쟁A단가", "경쟁B단가", "경쟁C단가"]].min(axis=1)
    df["최고경쟁가"] = df[["경쟁A단가", "경쟁B단가", "경쟁C단가"]].max(axis=1)

    # 최저 경쟁가 대비 / 업계평균 대비 가격 프리미엄률
    df["vs최저경쟁가(%)"] = ((df["당사단가(USD)"] - df["최저경쟁가"]) / df["최저경쟁가"] * 100).round(1)
    df["vs업계평균(%)"] = ((df["당사단가(USD)"] - df["업계평균"]) / df["업계평균"] * 100).round(1)

    # 포지션별 핵심 지표
    pos_metrics = {}
    for pos in ["최저가", "중간가", "프리미엄"]:
        subset = df[df["당사포지션"] == pos]
        if len(subset) > 0:
            pos_metrics[pos] = {
                "count": int(len(subset)),
                "avg_price": float(round(subset["당사단가(USD)"].mean(), 2)),
                "avg_claim": float(round(subset["클레임률(%)"].mean(), 2)),
                "avg_warranty": float(round(subset["보증(년)"].mean(), 2)),
                "avg_delivery": float(round(subset["납기(일)"].mean(), 1)),
                "avg_moq": float(round(subset["MOQ"].mean(), 0)),
                "avg_vs_industry": float(round(subset["vs업계평균(%)"].mean(), 1)),
                "avg_vs_cheapest": float(round(subset["vs최저경쟁가(%)"].mean(), 1)),
            }

    # 카테고리별 분석
    cat_data = {}
    for cat in sorted(df["품목"].unique()):
        sub = df[df["품목"] == cat]
        cat_data[cat] = {
            "count": int(len(sub)),
            "positions": {k: int(v) for k, v in sub["당사포지션"].value_counts().to_dict().items()},
            "avg_price": float(round(sub["당사단가(USD)"].mean(), 2)),
            "avg_claim": float(round(sub["클레임률(%)"].mean(), 2)),
            "avg_warranty": float(round(sub["보증(년)"].mean(), 2)),
            "avg_vs_industry": float(round(sub["vs업계평균(%)"].mean(), 1)),
        }

    # 차별점 분석
    diff_counts = {k: int(v) for k, v in df["주요차별점"].value_counts().to_dict().items()}
    diff_by_pos = {}
    for pos in pos_counts.keys():
        diff_by_pos[pos] = {
            k: int(v) for k, v in
            df[df["당사포지션"] == pos]["주요차별점"].value_counts().to_dict().items()
        }

    # 경쟁국가 빈도
    all_countries = []
    for col in ["경쟁A국가", "경쟁B국가", "경쟁C국가"]:
        all_countries.extend(df[col].dropna().tolist())
    country_counts = dict(Counter(all_countries).most_common())

    # 협상 논거 통계
    our_avg_claim = float(round(df["클레임률(%)"].mean(), 2))
    our_avg_warranty = float(round(df["보증(년)"].mean(), 2))
    our_avg_delivery = float(round(df["납기(일)"].mean(), 1))
    below_avg_count = int((df["당사단가(USD)"] < df["업계평균"]).sum())
    below_avg_pct = round(below_avg_count / total * 100, 1)

    below_avg_df = df[df["당사단가(USD)"] < df["업계평균"]]
    avg_discount_vs_industry = float(round(abs(below_avg_df["vs업계평균(%)"].mean()), 1)) if len(below_avg_df) > 0 else 0

    # 최저가 vs 프리미엄 클레임률 비교
    lowest_pos_claim = pos_metrics.get("최저가", {}).get("avg_claim", 0)
    premium_pos_claim = pos_metrics.get("프리미엄", {}).get("avg_claim", 0)
    mid_pos_claim = pos_metrics.get("중간가", {}).get("avg_claim", 0)

    # 프리미엄 포지션의 보증 평균
    premium_warranty = pos_metrics.get("프리미엄", {}).get("avg_warranty", 0)
    lowest_warranty = pos_metrics.get("최저가", {}).get("avg_warranty", 0)

    # 당사 vs 업계평균 전체 평균 차이
    avg_vs_industry_all = float(round(df["vs업계평균(%)"].mean(), 1))

    # 상세 테이블 데이터
    table_cols = ["No", "품목", "당사단가(USD)", "경쟁A국가", "경쟁A단가",
                  "경쟁B국가", "경쟁B단가", "경쟁C국가", "경쟁C단가",
                  "업계평균", "당사포지션", "MOQ", "납기(일)", "보증(년)",
                  "클레임률(%)", "주요차별점", "vs최저경쟁가(%)", "vs업계평균(%)"]
    available_cols = [c for c in table_cols if c in df.columns]
    table_data = []
    for row in df[available_cols].fillna("").to_dict("records"):
        clean = {}
        for k, v in row.items():
            if isinstance(v, float) and v != v:
                clean[k] = ""
            else:
                clean[k] = v
        table_data.append(clean)

    return {
        "total": total,
        "pos_counts": pos_counts,
        "pos_pcts": pos_pcts,
        "pos_metrics": pos_metrics,
        "cat_data": cat_data,
        "diff_counts": diff_counts,
        "diff_by_pos": diff_by_pos,
        "country_counts": country_counts,
        "our_avg_claim": our_avg_claim,
        "our_avg_warranty": our_avg_warranty,
        "our_avg_delivery": our_avg_delivery,
        "below_avg_pct": below_avg_pct,
        "below_avg_count": below_avg_count,
        "avg_discount_vs_industry": avg_discount_vs_industry,
        "avg_vs_industry_all": avg_vs_industry_all,
        "lowest_pos_claim": lowest_pos_claim,
        "premium_pos_claim": premium_pos_claim,
        "mid_pos_claim": mid_pos_claim,
        "premium_warranty": premium_warranty,
        "lowest_warranty": lowest_warranty,
        "table_data": table_data,
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }


def get_ai_insights(analysis: dict) -> str:
    """OpenAI API를 활용한 AI 인사이트 생성 (선택적)"""
    if not OPENAI_AVAILABLE:
        return ""
    try:
        client = OpenAI(api_key=OPENAI_KEY)
        pm = analysis["pos_metrics"]
        summary = f"""
분석 대상: 총 {analysis['total']}개 품목, 20개 카테고리
포지션 분포: 최저가 {analysis['pos_counts'].get('최저가',0)}개, 중간가 {analysis['pos_counts'].get('중간가',0)}개, 프리미엄 {analysis['pos_counts'].get('프리미엄',0)}개
평균 클레임률 - 최저가: {analysis['lowest_pos_claim']}%, 중간가: {analysis['mid_pos_claim']}%, 프리미엄: {analysis['premium_pos_claim']}%
평균 보증기간 - 최저가: {analysis['lowest_warranty']}년, 프리미엄: {analysis['premium_warranty']}년
업계평균 대비 저렴한 품목 비율: {analysis['below_avg_pct']}%
전체 평균 업계평균 대비: {analysis['avg_vs_industry_all']}%
주요 차별점 Top5: {list(analysis['diff_counts'].keys())[:5]}
        """
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {
                    "role": "system",
                    "content": "당신은 20년 경력의 B2B 가격 전략 전문가입니다. 데이터 기반의 실용적인 비즈니스 인사이트를 제공합니다."
                },
                {
                    "role": "user",
                    "content": f"""다음 경쟁사 가격 비교 데이터를 분석하여:
1. 우리 제품이 강조해야 할 핵심 차별점 3가지 (각각 구체적인 수치 포함)
2. 가격 협상 시 활용할 수 있는 논거 3가지 (각각 구체적인 수치와 반박 전략 포함)

를 HTML 형식(p, strong, ul 태그 활용)으로 작성해주세요.

{summary}"""
                }
            ],
            max_tokens=2000,
            temperature=0.7
        )
        content = response.choices[0].message.content
        # 마크다운 코드펜스(```html, ```) 및 말미 설명 문구 제거
        import re
        content = re.sub(r"```html\s*", "", content)
        content = re.sub(r"```\s*", "", content)
        # "이 HTML 코드에서는..." 형태의 불필요한 설명 문구 제거
        content = re.sub(r"\n이 HTML.*$", "", content, flags=re.DOTALL)
        return content.strip()
    except Exception as e:
        print(f"⚠️ OpenAI API 오류: {e}")
        return ""


def generate_html(analysis: dict, ai_content: str = "") -> str:
    """완전한 HTML 리포트 생성"""

    data_json = json.dumps(analysis, ensure_ascii=False, default=str)
    pm = analysis["pos_metrics"]

    # 포지션별 색상
    pos_colors = {"최저가": "#3b82f6", "중간가": "#f59e0b", "프리미엄": "#8b5cf6"}

    # KPI 카드용 데이터
    lowest_cnt = analysis["pos_counts"].get("최저가", 0)
    mid_cnt = analysis["pos_counts"].get("중간가", 0)
    prem_cnt = analysis["pos_counts"].get("프리미엄", 0)
    lowest_pct = analysis["pos_pcts"].get("최저가", 0)
    mid_pct = analysis["pos_pcts"].get("중간가", 0)
    prem_pct = analysis["pos_pcts"].get("프리미엄", 0)

    # 협상 논거 (데이터 기반 자동 생성)
    claim_diff = round(analysis["lowest_pos_claim"] - analysis["premium_pos_claim"], 2)
    warranty_diff = round(analysis["premium_warranty"] - analysis["lowest_warranty"], 2)
    tco_benefit_pct = round(claim_diff * 5, 1)  # 클레임 1% 차이 = 약 5% TCO 영향 추정

    # AI 인사이트 섹션
    ai_section = ""
    if ai_content:
        ai_section = f"""
        <div class="ai-section">
            <div class="ai-header">
                <span class="ai-badge">🤖 AI 인사이트 (GPT-4o)</span>
            </div>
            <div class="ai-content">{ai_content}</div>
        </div>
        """

    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>경쟁사 가격 비교 분석 리포트</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.0/dist/chart.umd.min.js"></script>
<style>
  :root {{
    --primary: #1e3a5f;
    --primary-light: #2d5a9e;
    --accent: #f97316;
    --success: #10b981;
    --warning: #f59e0b;
    --danger: #ef4444;
    --purple: #8b5cf6;
    --bg: #f0f4f8;
    --card: #ffffff;
    --text: #1e293b;
    --text-muted: #64748b;
    --border: #e2e8f0;
    --shadow: 0 2px 12px rgba(0,0,0,0.08);
    --radius: 12px;
  }}

  * {{ margin: 0; padding: 0; box-sizing: border-box; }}

  body {{
    font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, '맑은 고딕', sans-serif;
    background: var(--bg);
    color: var(--text);
    line-height: 1.6;
  }}

  /* 헤더 */
  .header {{
    background: linear-gradient(135deg, var(--primary) 0%, var(--primary-light) 100%);
    color: white;
    padding: 32px 40px;
    position: sticky;
    top: 0;
    z-index: 100;
    box-shadow: 0 4px 20px rgba(0,0,0,0.2);
  }}
  .header-inner {{ max-width: 1400px; margin: 0 auto; display: flex; justify-content: space-between; align-items: center; }}
  .header h1 {{ font-size: 1.6rem; font-weight: 700; letter-spacing: -0.5px; }}
  .header h1 span {{ color: #fbbf24; }}
  .header-meta {{ text-align: right; font-size: 0.85rem; opacity: 0.8; }}
  .header-meta strong {{ display: block; font-size: 1rem; opacity: 1; }}

  /* 메인 컨테이너 */
  .container {{ max-width: 1400px; margin: 0 auto; padding: 32px 24px; }}

  /* KPI 카드 */
  .kpi-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 16px; margin-bottom: 32px; }}
  .kpi-card {{
    background: var(--card);
    border-radius: var(--radius);
    padding: 20px 24px;
    box-shadow: var(--shadow);
    border-left: 4px solid var(--primary);
    transition: transform 0.2s;
  }}
  .kpi-card:hover {{ transform: translateY(-2px); }}
  .kpi-card.blue {{ border-color: #3b82f6; }}
  .kpi-card.amber {{ border-color: #f59e0b; }}
  .kpi-card.purple {{ border-color: #8b5cf6; }}
  .kpi-card.green {{ border-color: #10b981; }}
  .kpi-card.red {{ border-color: #ef4444; }}
  .kpi-label {{ font-size: 0.78rem; color: var(--text-muted); text-transform: uppercase; letter-spacing: 0.5px; margin-bottom: 6px; }}
  .kpi-value {{ font-size: 2rem; font-weight: 700; color: var(--primary); line-height: 1; }}
  .kpi-sub {{ font-size: 0.82rem; color: var(--text-muted); margin-top: 4px; }}
  .kpi-card.blue .kpi-value {{ color: #3b82f6; }}
  .kpi-card.amber .kpi-value {{ color: #d97706; }}
  .kpi-card.purple .kpi-value {{ color: #7c3aed; }}
  .kpi-card.green .kpi-value {{ color: #059669; }}
  .kpi-card.red .kpi-value {{ color: #dc2626; }}

  /* 탭 네비게이션 */
  .tabs {{ display: flex; gap: 4px; background: var(--card); border-radius: var(--radius); padding: 6px; box-shadow: var(--shadow); margin-bottom: 24px; }}
  .tab-btn {{
    flex: 1; padding: 10px 16px; border: none; background: transparent;
    border-radius: 8px; cursor: pointer; font-size: 0.9rem; font-weight: 600;
    color: var(--text-muted); transition: all 0.2s; white-space: nowrap;
  }}
  .tab-btn.active {{ background: var(--primary); color: white; }}
  .tab-btn:hover:not(.active) {{ background: var(--bg); color: var(--primary); }}

  /* 탭 패널 */
  .tab-panel {{ display: none; }}
  .tab-panel.active {{ display: block; }}

  /* 섹션 카드 */
  .section-card {{
    background: var(--card);
    border-radius: var(--radius);
    padding: 24px;
    box-shadow: var(--shadow);
    margin-bottom: 24px;
  }}
  .section-title {{
    font-size: 1.1rem; font-weight: 700; color: var(--primary);
    margin-bottom: 20px; padding-bottom: 12px;
    border-bottom: 2px solid var(--border);
    display: flex; align-items: center; gap: 8px;
  }}
  .section-title .badge {{
    font-size: 0.75rem; background: var(--primary); color: white;
    padding: 2px 8px; border-radius: 20px; font-weight: 500;
  }}

  /* 그리드 레이아웃 */
  .grid-2 {{ display: grid; grid-template-columns: 1fr 1fr; gap: 24px; }}
  .grid-3 {{ display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 24px; }}
  @media (max-width: 1024px) {{ .grid-2, .grid-3 {{ grid-template-columns: 1fr; }} }}

  /* 차트 컨테이너 */
  .chart-wrap {{ position: relative; height: 300px; }}
  .chart-wrap.tall {{ height: 420px; }}
  .chart-wrap.xtall {{ height: 560px; }}

  /* 포지션 배지 */
  .pos-badge {{
    display: inline-block; padding: 2px 10px; border-radius: 20px;
    font-size: 0.75rem; font-weight: 600;
  }}
  .pos-badge.최저가 {{ background: #dbeafe; color: #1d4ed8; }}
  .pos-badge.중간가 {{ background: #fef3c7; color: #92400e; }}
  .pos-badge.프리미엄 {{ background: #ede9fe; color: #5b21b6; }}

  /* 지표 테이블 */
  .metrics-table {{ width: 100%; border-collapse: collapse; font-size: 0.9rem; }}
  .metrics-table th {{
    background: var(--primary); color: white; padding: 10px 14px;
    text-align: left; font-weight: 600;
  }}
  .metrics-table td {{ padding: 10px 14px; border-bottom: 1px solid var(--border); }}
  .metrics-table tr:hover td {{ background: #f8fafc; }}
  .metrics-table .num {{ text-align: right; font-weight: 600; }}
  .metrics-table .pos-col {{ font-weight: 700; }}

  /* 협상 논거 카드 */
  .arg-grid {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 20px; margin-bottom: 24px; }}
  @media (max-width: 900px) {{ .arg-grid {{ grid-template-columns: 1fr; }} }}
  .arg-card {{
    background: var(--card);
    border-radius: var(--radius);
    padding: 24px;
    box-shadow: var(--shadow);
    border-top: 4px solid var(--primary);
    position: relative;
    overflow: hidden;
    display: flex;
    flex-direction: column;
  }}
  .arg-card::before {{
    content: attr(data-num);
    position: absolute; top: -10px; right: 16px;
    font-size: 5rem; font-weight: 900; color: var(--primary);
    opacity: 0.07; line-height: 1;
  }}
  .arg-card.green {{ border-color: var(--success); }}
  .arg-card.amber {{ border-color: var(--warning); }}
  .arg-card.purple {{ border-color: var(--purple); }}
  .arg-card h3 {{ font-size: 1rem; font-weight: 700; color: var(--primary); margin-bottom: 12px; }}
  .arg-card.green h3 {{ color: #065f46; }}
  .arg-card.amber h3 {{ color: #92400e; }}
  .arg-card.purple h3 {{ color: #4c1d95; }}
  .arg-stat {{
    background: var(--bg); border-radius: 8px; padding: 12px 16px;
    margin: 10px 0; font-size: 0.88rem;
  }}
  .arg-stat .stat-num {{ font-size: 1.5rem; font-weight: 700; display: block; }}
  .arg-stat .stat-num.green {{ color: var(--success); }}
  .arg-stat .stat-num.amber {{ color: var(--warning); }}
  .arg-stat .stat-num.purple {{ color: var(--purple); }}
  .arg-point {{
    font-size: 0.85rem; color: var(--text-muted);
    margin-top: 10px; line-height: 1.7;
    list-style: none; padding: 0;
  }}
  .arg-point li {{
    position: relative;
    padding-left: 16px;
    margin-bottom: 8px;
  }}
  .arg-point li::before {{
    content: "–";
    position: absolute; left: 0; top: 0;
    color: var(--text-muted);
    font-weight: 700;
  }}
  .arg-point li strong {{ color: var(--text); }}
  .highlight-box {{
    background: linear-gradient(135deg, #f0fdf4, #dcfce7);
    border: 1px solid #86efac;
    border-radius: 8px; padding: 10px 14px; margin-top: auto;
    padding-top: 14px;
    font-size: 0.85rem; color: #166534;
  }}

  /* 데이터 테이블 */
  .table-toolbar {{
    display: flex; gap: 12px; margin-bottom: 16px;
    flex-wrap: wrap; align-items: center;
  }}
  .search-input {{
    flex: 1; min-width: 200px; padding: 9px 14px;
    border: 1px solid var(--border); border-radius: 8px;
    font-size: 0.9rem; outline: none;
  }}
  .search-input:focus {{ border-color: var(--primary-light); box-shadow: 0 0 0 3px rgba(45,90,158,0.1); }}
  .filter-select {{
    padding: 9px 14px; border: 1px solid var(--border);
    border-radius: 8px; font-size: 0.9rem; background: white; cursor: pointer;
  }}
  .table-wrap {{ overflow-x: auto; }}
  .data-table {{ width: 100%; border-collapse: collapse; font-size: 0.83rem; }}
  .data-table thead tr {{ background: var(--primary); color: white; }}
  .data-table th {{
    padding: 10px 12px; text-align: left; font-weight: 600;
    white-space: nowrap; cursor: pointer; user-select: none;
  }}
  .data-table th:hover {{ background: var(--primary-light); }}
  .data-table td {{ padding: 8px 12px; border-bottom: 1px solid var(--border); white-space: nowrap; }}
  .data-table tr:hover td {{ background: #f8fafc; }}
  .data-table .num {{ text-align: right; }}
  .premium-row {{ background: #faf5ff !important; }}
  .lowest-row {{ background: #eff6ff !important; }}
  .pagination {{ display: flex; gap: 6px; margin-top: 14px; justify-content: center; flex-wrap: wrap; }}
  .page-btn {{
    padding: 6px 12px; border: 1px solid var(--border);
    border-radius: 6px; cursor: pointer; background: white; font-size: 0.85rem;
  }}
  .page-btn.active {{ background: var(--primary); color: white; border-color: var(--primary); }}
  .page-btn:hover:not(.active) {{ background: var(--bg); }}
  .table-info {{ font-size: 0.85rem; color: var(--text-muted); margin-bottom: 8px; }}

  /* AI 섹션 */
  .ai-section {{
    background: linear-gradient(135deg, #f0f9ff, #e0f2fe);
    border: 1px solid #7dd3fc;
    border-radius: var(--radius); padding: 24px;
    margin-bottom: 24px;
  }}
  .ai-header {{ margin-bottom: 14px; }}
  .ai-badge {{
    background: linear-gradient(135deg, #0ea5e9, #6366f1);
    color: white; padding: 4px 14px; border-radius: 20px;
    font-size: 0.82rem; font-weight: 600;
  }}
  .ai-content {{ font-size: 0.92rem; line-height: 1.8; color: var(--text); }}

  /* AI 인사이트 내부 요소 스타일 */
  .ai-content p {{ margin: 0 0 6px; }}
  .ai-content p > strong {{
    display: block;
    font-size: 1rem; font-weight: 700;
    color: var(--primary);
    margin: 18px 0 10px;
    padding-bottom: 8px;
    border-bottom: 2px solid var(--border);
  }}
  .ai-content p:first-child > strong {{ margin-top: 0; }}
  .ai-content ul {{
    margin: 0 0 10px;
    padding-left: 20px;
    list-style: none;
  }}
  .ai-content ul li {{
    position: relative;
    margin-bottom: 14px;
    padding-left: 12px;
    line-height: 1.7;
  }}
  .ai-content ul li::before {{
    content: "▸";
    position: absolute; left: -4px; top: 0;
    color: var(--primary-light); font-size: 0.8rem;
  }}
  /* 반박 전략 박스 (JS로 생성) */
  .counter-strategy {{
    margin-top: 8px;
    margin-left: 4px;
    padding: 8px 14px;
    background: linear-gradient(135deg, #fffbeb, #fef3c7);
    border-left: 3px solid #f59e0b;
    border-radius: 0 6px 6px 0;
    font-size: 0.83rem;
    color: #78350f;
    line-height: 1.6;
  }}
  .counter-strategy strong {{ color: #92400e; }}

  /* 차별점 카드 */
  .diff-cards {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(200px, 1fr)); gap: 12px; }}
  .diff-card {{
    background: var(--card); border-radius: 8px; padding: 14px 16px;
    box-shadow: var(--shadow); display: flex; align-items: center; gap: 12px;
  }}
  .diff-icon {{
    width: 40px; height: 40px; border-radius: 10px;
    background: var(--primary); color: white;
    display: flex; align-items: center; justify-content: center;
    font-size: 1.2rem; flex-shrink: 0;
  }}
  .diff-info .diff-name {{ font-weight: 600; font-size: 0.88rem; }}
  .diff-info .diff-cnt {{ font-size: 0.8rem; color: var(--text-muted); }}
  .diff-bar {{ height: 4px; background: var(--border); border-radius: 2px; margin-top: 4px; overflow: hidden; }}
  .diff-bar-fill {{ height: 100%; background: var(--primary); border-radius: 2px; }}

  /* 국가 배지 */
  .country-chips {{ display: flex; flex-wrap: wrap; gap: 8px; }}
  .country-chip {{
    padding: 4px 12px; border-radius: 20px; font-size: 0.82rem; font-weight: 600;
    background: var(--bg); color: var(--text); border: 1px solid var(--border);
  }}

  /* 반응형 */
  @media (max-width: 768px) {{
    .header {{ padding: 20px 16px; }}
    .header-inner {{ flex-direction: column; gap: 8px; text-align: center; }}
    .container {{ padding: 16px 12px; }}
    .tabs {{ flex-wrap: wrap; }}
    .arg-grid {{ grid-template-columns: 1fr; }}
  }}

  .footer {{
    text-align: center; color: var(--text-muted); font-size: 0.82rem;
    padding: 24px; margin-top: 8px;
  }}
</style>
</head>
<body>

<!-- 헤더 -->
<div class="header">
  <div class="header-inner">
    <div>
      <h1>📊 경쟁사 가격 비교 <span>분석 리포트</span></h1>
      <div style="font-size:0.85rem;opacity:0.8;margin-top:4px;">Competitive Pricing Intelligence Report</div>
    </div>
    <div class="header-meta">
      <strong>생성일시: {analysis["generated_at"]}</strong>
      분석 품목: {analysis["total"]}개 · 카테고리: {len(analysis["cat_data"])}개
    </div>
  </div>
</div>

<div class="container">

  <!-- KPI 카드 -->
  <div class="kpi-grid">
    <div class="kpi-card" style="border-color:var(--primary)">
      <div class="kpi-label">총 분석 품목</div>
      <div class="kpi-value" style="color:var(--primary)">{analysis["total"]}</div>
      <div class="kpi-sub">{len(analysis["cat_data"])}개 카테고리</div>
    </div>
    <div class="kpi-card blue">
      <div class="kpi-label">최저가 포지션</div>
      <div class="kpi-value">{lowest_cnt}</div>
      <div class="kpi-sub">전체의 {lowest_pct}% · 경쟁사 최저가</div>
    </div>
    <div class="kpi-card amber">
      <div class="kpi-label">중간가 포지션</div>
      <div class="kpi-value">{mid_cnt}</div>
      <div class="kpi-sub">전체의 {mid_pct}% · 중간 밸류</div>
    </div>
    <div class="kpi-card purple">
      <div class="kpi-label">프리미엄 포지션</div>
      <div class="kpi-value">{prem_cnt}</div>
      <div class="kpi-sub">전체의 {prem_pct}% · 고부가가치</div>
    </div>
    <div class="kpi-card green">
      <div class="kpi-label">평균 클레임률</div>
      <div class="kpi-value">{analysis["our_avg_claim"]}%</div>
      <div class="kpi-sub">품질 신뢰도 지표</div>
    </div>
    <div class="kpi-card" style="border-color:var(--success)">
      <div class="kpi-label">업계평균 이하 비율</div>
      <div class="kpi-value" style="color:var(--success)">{analysis["below_avg_pct"]}%</div>
      <div class="kpi-sub">{analysis["below_avg_count"]}개 품목이 업계평균보다 저렴</div>
    </div>
  </div>

  <!-- 탭 네비게이션 -->
  <div class="tabs">
    <button class="tab-btn active" onclick="switchTab('tab-pos')">📈 가격 포지셔닝 분석</button>
    <button class="tab-btn" onclick="switchTab('tab-diff')">⭐ 우리 제품 차별점</button>
    <button class="tab-btn" onclick="switchTab('tab-nego')">💼 가격 협상 논거</button>
    <button class="tab-btn" onclick="switchTab('tab-data')">📋 상세 데이터</button>
  </div>

  <!-- 탭 1: 가격 포지셔닝 -->
  <div id="tab-pos" class="tab-panel active">

    <div class="grid-2">
      <div class="section-card">
        <div class="section-title">📊 전체 가격 포지션 분포</div>
        <div class="chart-wrap"><canvas id="posDonut"></canvas></div>
      </div>
      <div class="section-card">
        <div class="section-title">🌍 주요 경쟁국가 분포</div>
        <div class="chart-wrap"><canvas id="countryBar"></canvas></div>
      </div>
    </div>

    <div class="section-card">
      <div class="section-title">🏭 카테고리별 포지션 분포</div>
      <div class="chart-wrap xtall"><canvas id="catPositionBar"></canvas></div>
    </div>

    <div class="section-card">
      <div class="section-title">📋 포지션별 핵심 지표 비교</div>
      <div style="overflow-x:auto">
        <table class="metrics-table">
          <thead>
            <tr>
              <th>포지션</th>
              <th>품목 수</th>
              <th>평균 단가(USD)</th>
              <th>업계평균 대비</th>
              <th>최저경쟁가 대비</th>
              <th>평균 클레임률</th>
              <th>평균 보증(년)</th>
              <th>평균 납기(일)</th>
              <th>평균 MOQ</th>
            </tr>
          </thead>
          <tbody>
            {"".join([
                f"""<tr>
                  <td><span class="pos-badge {pos}">{pos}</span></td>
                  <td class="num">{m['count']}</td>
                  <td class="num">${m['avg_price']:,.1f}</td>
                  <td class="num" style="color:{'#dc2626' if m['avg_vs_industry']>0 else '#059669'}">{'+' if m['avg_vs_industry']>0 else ''}{m['avg_vs_industry']}%</td>
                  <td class="num" style="color:{'#dc2626' if m['avg_vs_cheapest']>0 else '#059669'}">{'+' if m['avg_vs_cheapest']>0 else ''}{m['avg_vs_cheapest']}%</td>
                  <td class="num">{m['avg_claim']}%</td>
                  <td class="num">{m['avg_warranty']}년</td>
                  <td class="num">{m['avg_delivery']}일</td>
                  <td class="num">{int(m['avg_moq']):,}</td>
                </tr>"""
                for pos, m in analysis["pos_metrics"].items()
            ])}
          </tbody>
        </table>
      </div>
    </div>

    <div class="section-card">
      <div class="section-title">📉 포지션별 클레임률 · 보증기간 · 납기 비교</div>
      <div class="chart-wrap"><canvas id="posQualityBar"></canvas></div>
    </div>

  </div>

  <!-- 탭 2: 차별점 분석 -->
  <div id="tab-diff" class="tab-panel">

    {ai_section}

    <div class="section-card">
      <div class="section-title">⭐ 주요 차별점 빈도 분석 <span class="badge">{len(analysis["diff_counts"])}개 유형</span></div>
      <div class="grid-2">
        <div class="chart-wrap tall"><canvas id="diffBar"></canvas></div>
        <div>
          <div class="diff-cards" id="diffCards"></div>
        </div>
      </div>
    </div>

    <div class="section-card">
      <div class="section-title">🎯 포지션별 차별점 분포</div>
      <div class="chart-wrap tall"><canvas id="diffPosBar"></canvas></div>
    </div>

    <div class="section-card">
      <div class="section-title">📌 강조해야 할 핵심 차별점 전략</div>
      <div class="arg-grid">
        <div class="arg-card green" data-num="1">
          <h3>🏆 프리미엄 품질 입증</h3>
          <div class="arg-stat">
            <span class="stat-num green">{analysis['premium_pos_claim']}%</span>
            프리미엄 제품 평균 클레임률
          </div>
          <ul class="arg-point">
            <li>최저가 대비 <strong>{claim_diff}%p 낮은 클레임률</strong></li>
            <li>국내 AS 지원 · KC인증 · 글로벌 인증 보유</li>
            <li>품질 문제로 인한 추가 비용 최소화</li>
          </ul>
          <div class="highlight-box">💡 "품질 비용"까지 포함하면 실질 경쟁력 우위</div>
        </div>
        <div class="arg-card amber" data-num="2">
          <h3>⚡ 신속 대응 · 재고 경쟁력</h3>
          <div class="arg-stat">
            <span class="stat-num amber">{analysis['our_avg_delivery']}일</span>
            평균 납기일
          </div>
          <ul class="arg-point">
            <li>국내 재고 보유 품목으로 납기 단축</li>
            <li>빠른 대응 · 납기 최단 차별점 보유</li>
            <li>공급망 리스크 대응력 입증</li>
          </ul>
          <div class="highlight-box" style="background:linear-gradient(135deg,#fffbeb,#fef3c7);border-color:#fcd34d;color:#92400e">💡 긴급 수요 대응 → 고객 신뢰도 = 장기 관계</div>
        </div>
        <div class="arg-card purple" data-num="3">
          <h3>🌐 원산지 · 인증 차별화</h3>
          <div class="arg-stat">
            <span class="stat-num purple">{analysis['our_avg_warranty']}년</span>
            평균 보증기간
          </div>
          <ul class="arg-point">
            <li>원산지 Korea · KC인증 · 글로벌 인증</li>
            <li>커스텀 OEM · 에너지효율 1등급</li>
            <li>규제 준수 및 인증 관련 리스크 제거</li>
          </ul>
          <div class="highlight-box" style="background:linear-gradient(135deg,#f5f3ff,#ede9fe);border-color:#c4b5fd;color:#4c1d95">💡 인증 취득 비용 절감 → 숨은 가치 강조</div>
        </div>
      </div>
    </div>
  </div>

  <!-- 탭 3: 협상 논거 -->
  <div id="tab-nego" class="tab-panel">

    <div class="section-card" style="background:linear-gradient(135deg,#1e3a5f,#2d5a9e);color:white;margin-bottom:24px">
      <div style="font-size:1.2rem;font-weight:700;margin-bottom:8px">💼 가격 협상 핵심 전략 요약</div>
      <div style="opacity:0.85;font-size:0.92rem;line-height:1.8">
        500개 품목, 1,500개 가격 데이터 포인트 분석 결과 — 다음 3가지 논거로 협상 우위를 확보하세요.
        <strong style="color:#fbbf24"> 단순 단가 비교</strong>에서
        <strong style="color:#34d399"> 총소유비용(TCO) 비교</strong>로 전환하는 것이 핵심 전략입니다.
      </div>
    </div>

    <div class="arg-grid">

      <!-- 논거 1 -->
      <div class="arg-card green" data-num="1">
        <h3>✅ 논거 1: 낮은 클레임률 = 총소유비용(TCO) 절감</h3>
        <div class="arg-stat">
          <span class="stat-num green">{analysis['our_avg_claim']}%</span>
          당사 평균 클레임률
        </div>
        <ul class="arg-point">
          <li>당사 클레임률 <strong>{analysis['our_avg_claim']}%</strong> vs 최저가 경쟁군 <strong>{analysis['lowest_pos_claim']}%</strong></li>
          <li>클레임 1건당 처리 비용(물류+AS+기회비용) 고려 시 실질 절감 효과 발생</li>
          <li>프리미엄 포지션 제품 클레임률 <strong>{analysis['premium_pos_claim']}%</strong>로 최저가 대비 <strong>{claim_diff}%p 낮음</strong></li>
        </ul>
        <div class="highlight-box">
          📌 <strong>협상 스크립트:</strong> "표면 단가 10% 저렴한 제품의 클레임률이 {claim_diff}%p 높다면, 100개 납품 시 추가 {round(claim_diff,1)}개의 클레임 처리 비용이 발생합니다. 그 비용까지 포함하면 당사 제품이 더 경제적입니다."
        </div>
      </div>

      <!-- 논거 2 -->
      <div class="arg-card amber" data-num="2">
        <h3>🔒 논거 2: 보증 기간 우위 = 장기 비용 절감</h3>
        <div class="arg-stat">
          <span class="stat-num amber">{analysis['our_avg_warranty']}년</span>
          당사 평균 보증기간
        </div>
        <ul class="arg-point">
          <li>당사 평균 보증 <strong>{analysis['our_avg_warranty']}년</strong> vs 프리미엄군 <strong>{analysis['premium_warranty']}년</strong></li>
          <li>최저가군 평균 보증 <strong>{analysis['lowest_warranty']}년</strong> 대비 <strong>{warranty_diff}년 우위</strong></li>
          <li>보증기간 중 AS 비용 전액 당사 부담 → 구매사 리스크 제거</li>
          <li>내용연수 기준 단위당 실질 비용 비교 시 경쟁력 확보</li>
        </ul>
        <div class="highlight-box" style="background:linear-gradient(135deg,#fffbeb,#fef3c7);border-color:#fcd34d;color:#92400e">
          📌 <strong>협상 스크립트:</strong> "경쟁사 제품의 보증기간이 {analysis['lowest_warranty']}년이라면, 추가 {warranty_diff}년간의 유지보수 비용을 직접 부담해야 합니다. 그 비용을 현재 가격에 더하면 당사 제품이 더 합리적입니다."
        </div>
      </div>

      <!-- 논거 3 -->
      <div class="arg-card purple" data-num="3">
        <h3>📊 논거 3: 업계평균 대비 가격 경쟁력</h3>
        <div class="arg-stat">
          <span class="stat-num purple">{analysis['below_avg_pct']}%</span>
          업계평균 이하 품목 비율
        </div>
        <ul class="arg-point">
          <li>전체 품목의 <strong>{analysis['below_avg_pct']}%</strong>({analysis['below_avg_count']}개)가 업계평균보다 저렴</li>
          <li>업계평균 대비 평균 <strong>{analysis['avg_discount_vs_industry']}% 할인</strong> 적용 중인 품목 다수</li>
          <li>전체 평균 단가는 업계평균 대비 <strong>{analysis['avg_vs_industry_all']:+}%</strong></li>
          <li>글로벌 인증 · Korea 원산지 · KC인증 감안 시 프리미엄 정당성 확보</li>
        </ul>
        <div class="highlight-box" style="background:linear-gradient(135deg,#f5f3ff,#ede9fe);border-color:#c4b5fd;color:#4c1d95">
          📌 <strong>협상 스크립트:</strong> "동일 카테고리 업계 평균 단가 대비 당사는 합리적인 수준입니다. 한국산 품질 기준과 KC인증, 글로벌 인증을 보유한 제품으로 이 가격은 이미 경쟁력 있는 조건입니다."
        </div>
      </div>

    </div>

    <!-- 협상 지원 차트 -->
    <div class="grid-2">
      <div class="section-card">
        <div class="section-title">📉 포지션별 클레임률 비교 (핵심 논거)</div>
        <div class="chart-wrap"><canvas id="nego1Chart"></canvas></div>
      </div>
      <div class="section-card">
        <div class="section-title">🛡️ 포지션별 보증기간 비교 (핵심 논거)</div>
        <div class="chart-wrap"><canvas id="nego2Chart"></canvas></div>
      </div>
    </div>

    <div class="section-card">
      <div class="section-title">🧮 카테고리별 업계평균 대비 당사 가격 포지션</div>
      <div class="chart-wrap tall"><canvas id="nego3Chart"></canvas></div>
    </div>

  </div>

  <!-- 탭 4: 상세 데이터 -->
  <div id="tab-data" class="tab-panel">
    <div class="section-card">
      <div class="section-title">📋 전체 품목 데이터 <span class="badge">{analysis["total"]}건</span></div>
      <div class="table-toolbar">
        <input class="search-input" id="tableSearch" placeholder="🔍 품목명, 차별점 검색..." oninput="filterTable()">
        <select class="filter-select" id="posFilter" onchange="filterTable()">
          <option value="">전체 포지션</option>
          <option value="최저가">최저가</option>
          <option value="중간가">중간가</option>
          <option value="프리미엄">프리미엄</option>
        </select>
        <select class="filter-select" id="catFilter" onchange="filterTable()">
          <option value="">전체 카테고리</option>
          {"".join([f'<option value="{cat}">{cat}</option>' for cat in sorted(analysis["cat_data"].keys())])}
        </select>
        <button class="page-btn" onclick="exportCSV()" style="background:var(--success);color:white;border-color:var(--success)">⬇ CSV 다운로드</button>
      </div>
      <div class="table-info" id="tableInfo">전체 {analysis["total"]}건 표시 중</div>
      <div class="table-wrap">
        <table class="data-table" id="dataTable">
          <thead>
            <tr>
              <th onclick="sortTable(0)">No ↕</th>
              <th onclick="sortTable(1)">품목 ↕</th>
              <th onclick="sortTable(2)">당사단가(USD) ↕</th>
              <th>경쟁A(국가/단가)</th>
              <th>경쟁B(국가/단가)</th>
              <th>경쟁C(국가/단가)</th>
              <th onclick="sortTable(9)">업계평균 ↕</th>
              <th onclick="sortTable(10)">포지션 ↕</th>
              <th onclick="sortTable(16)">vs최저경쟁가 ↕</th>
              <th onclick="sortTable(17)">vs업계평균 ↕</th>
              <th onclick="sortTable(14)">클레임률 ↕</th>
              <th onclick="sortTable(13)">보증(년) ↕</th>
              <th onclick="sortTable(12)">납기(일) ↕</th>
              <th>MOQ</th>
              <th>주요차별점</th>
            </tr>
          </thead>
          <tbody id="tableBody"></tbody>
        </table>
      </div>
      <div class="pagination" id="pagination"></div>
    </div>
  </div>

</div>

<div class="footer">
  경쟁사 가격 비교 분석 리포트 · 생성일: {analysis["generated_at"]} · 분석 품목 {analysis["total"]}개
</div>

<script>
const DATA = {data_json};

// 탭 전환
function switchTab(id) {{
  document.querySelectorAll('.tab-panel').forEach(p => p.classList.remove('active'));
  document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
  document.getElementById(id).classList.add('active');
  event.target.classList.add('active');
  if (id === 'tab-data') initTable();
}}

// Chart.js 공통 옵션
Chart.defaults.font.family = "'Segoe UI', '맑은 고딕', sans-serif";
Chart.defaults.plugins.legend.position = 'bottom';

// 색상 팔레트
const POS_COLORS = {{ '최저가': '#3b82f6', '중간가': '#f59e0b', '프리미엄': '#8b5cf6' }};
const COUNTRY_COLORS = ['#3b82f6','#10b981','#f59e0b','#ef4444','#8b5cf6','#ec4899','#06b6d4','#84cc16'];

// 포지션 도넛 차트
(function() {{
  const ctx = document.getElementById('posDonut').getContext('2d');
  const labels = Object.keys(DATA.pos_counts);
  const values = Object.values(DATA.pos_counts);
  const colors = labels.map(l => POS_COLORS[l]);
  new Chart(ctx, {{
    type: 'doughnut',
    data: {{
      labels: labels.map((l,i) => `${{l}} (${{DATA.pos_pcts[l]}}%)`),
      datasets: [{{ data: values, backgroundColor: colors, borderWidth: 3, borderColor: '#fff', hoverOffset: 8 }}]
    }},
    options: {{
      responsive: true, maintainAspectRatio: false,
      plugins: {{
        legend: {{ position: 'right', labels: {{ padding: 16, font: {{ size: 13, weight: 'bold' }} }} }},
        tooltip: {{
          callbacks: {{
            label: (ctx) => ` ${{ctx.label}}: ${{ctx.raw}}개`
          }}
        }}
      }}
    }}
  }});
}})();

// 경쟁국가 바 차트
(function() {{
  const ctx = document.getElementById('countryBar').getContext('2d');
  const countries = Object.keys(DATA.country_counts).slice(0, 10);
  const counts = countries.map(c => DATA.country_counts[c]);
  new Chart(ctx, {{
    type: 'bar',
    data: {{
      labels: countries,
      datasets: [{{ label: '출현 횟수', data: counts, backgroundColor: COUNTRY_COLORS, borderRadius: 6 }}]
    }},
    options: {{
      responsive: true, maintainAspectRatio: false,
      plugins: {{ legend: {{ display: false }} }},
      scales: {{
        y: {{ beginAtZero: true, ticks: {{ stepSize: 50 }} }},
        x: {{ grid: {{ display: false }} }}
      }}
    }}
  }});
}})();

// 카테고리별 포지션 누적 바 차트
(function() {{
  const ctx = document.getElementById('catPositionBar').getContext('2d');
  const cats = Object.keys(DATA.cat_data);
  const positions = ['최저가', '중간가', '프리미엄'];
  const datasets = positions.map(pos => ({{
    label: pos,
    data: cats.map(c => (DATA.cat_data[c].positions[pos] || 0)),
    backgroundColor: POS_COLORS[pos],
    borderRadius: 4,
  }}));
  new Chart(ctx, {{
    type: 'bar',
    data: {{ labels: cats, datasets }},
    options: {{
      responsive: true, maintainAspectRatio: false,
      indexAxis: 'y',
      plugins: {{
        legend: {{ position: 'top' }},
        tooltip: {{
          callbacks: {{
            title: (items) => items[0].label,
            label: (item) => ` ${{item.dataset.label}}: ${{item.raw}}개`
          }}
        }}
      }},
      scales: {{
        x: {{ stacked: true, beginAtZero: true }},
        y: {{ stacked: true, grid: {{ display: false }}, ticks: {{ font: {{ size: 11 }} }} }}
      }}
    }}
  }});
}})();

// 포지션별 품질 지표 비교 차트
(function() {{
  const ctx = document.getElementById('posQualityBar').getContext('2d');
  const positions = Object.keys(DATA.pos_metrics);
  new Chart(ctx, {{
    type: 'bar',
    data: {{
      labels: positions,
      datasets: [
        {{ label: '평균 클레임률(%)', data: positions.map(p => DATA.pos_metrics[p].avg_claim), backgroundColor: '#ef4444', borderRadius: 6 }},
        {{ label: '평균 보증(년)', data: positions.map(p => DATA.pos_metrics[p].avg_warranty), backgroundColor: '#10b981', borderRadius: 6 }},
        {{ label: '평균 납기(일)/10', data: positions.map(p => +(DATA.pos_metrics[p].avg_delivery/10).toFixed(2)), backgroundColor: '#3b82f6', borderRadius: 6 }},
      ]
    }},
    options: {{
      responsive: true, maintainAspectRatio: false,
      plugins: {{
        legend: {{ position: 'top' }},
        tooltip: {{
          callbacks: {{
            label: (item) => {{
              if (item.datasetIndex === 2) return ` 납기: ${{+(item.raw*10).toFixed(1)}}일`;
              return ` ${{item.dataset.label}}: ${{item.raw}}`;
            }}
          }}
        }}
      }},
      scales: {{
        y: {{ beginAtZero: true }},
        x: {{ grid: {{ display: false }} }}
      }}
    }}
  }});
}})();

// 차별점 바 차트
(function() {{
  const ctx = document.getElementById('diffBar').getContext('2d');
  const diffs = Object.keys(DATA.diff_counts);
  const vals = Object.values(DATA.diff_counts);
  const maxVal = Math.max(...vals);
  const bgColors = vals.map((v, i) => `hsl(${{200 + i * 25}}, 70%, 55%)`);
  new Chart(ctx, {{
    type: 'bar',
    data: {{
      labels: diffs,
      datasets: [{{ label: '품목 수', data: vals, backgroundColor: bgColors, borderRadius: 6 }}]
    }},
    options: {{
      responsive: true, maintainAspectRatio: false,
      indexAxis: 'y',
      plugins: {{ legend: {{ display: false }} }},
      scales: {{
        x: {{ beginAtZero: true }},
        y: {{ grid: {{ display: false }}, ticks: {{ font: {{ size: 12 }} }} }}
      }}
    }}
  }});

  // 차별점 카드 렌더링
  const container = document.getElementById('diffCards');
  const maxCount = Math.max(...vals);
  const icons = {{ '커스텀 OEM': '🔧', '국내 AS 지원': '🛠️', '에너지효율 1등급': '⚡', 'KC인증 보유': '✅', '원산지 Korea': '🇰🇷', '빠른 대응': '🚀', '품질 최상': '🏆', '글로벌 인증': '🌐', '납기 최단': '⏱️', '국내 재고': '📦' }};
  container.innerHTML = diffs.map((d, i) => `
    <div class="diff-card">
      <div class="diff-icon" style="background:hsl(${{200+i*25}},70%,50%)">${{icons[d] || '⭐'}}</div>
      <div class="diff-info">
        <div class="diff-name">${{d}}</div>
        <div class="diff-cnt">${{vals[i]}}개 품목</div>
        <div class="diff-bar"><div class="diff-bar-fill" style="width:${{vals[i]/maxCount*100}}%;background:hsl(${{200+i*25}},70%,50%)"></div></div>
      </div>
    </div>
  `).join('');
}})();

// 포지션별 차별점 분포
(function() {{
  const ctx = document.getElementById('diffPosBar').getContext('2d');
  const allDiffs = Object.keys(DATA.diff_counts);
  const positions = Object.keys(DATA.diff_by_pos);
  const datasets = positions.map(pos => ({{
    label: pos,
    data: allDiffs.map(d => DATA.diff_by_pos[pos][d] || 0),
    backgroundColor: POS_COLORS[pos],
    borderRadius: 4,
  }}));
  new Chart(ctx, {{
    type: 'bar',
    data: {{ labels: allDiffs, datasets }},
    options: {{
      responsive: true, maintainAspectRatio: false,
      plugins: {{ legend: {{ position: 'top' }} }},
      scales: {{
        x: {{ stacked: false, grid: {{ display: false }}, ticks: {{ font: {{ size: 11 }} }} }},
        y: {{ beginAtZero: true }}
      }}
    }}
  }});
}})();

// 협상 논거 차트 1 - 클레임률 비교
(function() {{
  const ctx = document.getElementById('nego1Chart').getContext('2d');
  const positions = Object.keys(DATA.pos_metrics);
  const claims = positions.map(p => DATA.pos_metrics[p].avg_claim);
  new Chart(ctx, {{
    type: 'bar',
    data: {{
      labels: positions,
      datasets: [{{
        label: '평균 클레임률 (%)',
        data: claims,
        backgroundColor: positions.map(p => POS_COLORS[p]),
        borderRadius: 8,
      }}]
    }},
    options: {{
      responsive: true, maintainAspectRatio: false,
      plugins: {{
        legend: {{ display: false }},
        tooltip: {{ callbacks: {{ label: (item) => ` 클레임률: ${{item.raw}}%` }} }}
      }},
      scales: {{
        y: {{ beginAtZero: true, title: {{ display: true, text: '클레임률 (%)' }} }},
        x: {{ grid: {{ display: false }} }}
      }}
    }}
  }});
}})();

// 협상 논거 차트 2 - 보증기간 비교
(function() {{
  const ctx = document.getElementById('nego2Chart').getContext('2d');
  const positions = Object.keys(DATA.pos_metrics);
  const warranties = positions.map(p => DATA.pos_metrics[p].avg_warranty);
  new Chart(ctx, {{
    type: 'bar',
    data: {{
      labels: positions,
      datasets: [{{
        label: '평균 보증기간 (년)',
        data: warranties,
        backgroundColor: positions.map(p => POS_COLORS[p]),
        borderRadius: 8,
      }}]
    }},
    options: {{
      responsive: true, maintainAspectRatio: false,
      plugins: {{
        legend: {{ display: false }},
        tooltip: {{ callbacks: {{ label: (item) => ` 보증기간: ${{item.raw}}년` }} }}
      }},
      scales: {{
        y: {{ beginAtZero: true, title: {{ display: true, text: '보증기간 (년)' }} }},
        x: {{ grid: {{ display: false }} }}
      }}
    }}
  }});
}})();

// 협상 논거 차트 3 - 카테고리별 업계평균 대비
(function() {{
  const ctx = document.getElementById('nego3Chart').getContext('2d');
  const cats = Object.keys(DATA.cat_data);
  const vals = cats.map(c => DATA.cat_data[c].avg_vs_industry);
  const colors = vals.map(v => v > 0 ? '#ef4444' : '#10b981');
  new Chart(ctx, {{
    type: 'bar',
    data: {{
      labels: cats,
      datasets: [{{
        label: '업계평균 대비(%)',
        data: vals,
        backgroundColor: colors,
        borderRadius: 4,
      }}]
    }},
    options: {{
      responsive: true, maintainAspectRatio: false,
      plugins: {{
        legend: {{ display: false }},
        tooltip: {{ callbacks: {{ label: (item) => ` 업계평균 대비: ${{item.raw > 0 ? '+' : ''}}${{item.raw}}%` }} }}
      }},
      scales: {{
        y: {{ title: {{ display: true, text: '업계평균 대비 (%)' }} }},
        x: {{ grid: {{ display: false }}, ticks: {{ font: {{ size: 11 }}, maxRotation: 45 }} }}
      }}
    }}
  }});
}})();

// ===== 데이터 테이블 =====
let allRows = DATA.table_data;
let filteredRows = [...allRows];
let currentPage = 1;
const PAGE_SIZE = 20;
let sortCol = -1;
let sortAsc = true;

function filterTable() {{
  const search = document.getElementById('tableSearch').value.toLowerCase();
  const pos = document.getElementById('posFilter').value;
  const cat = document.getElementById('catFilter').value;
  filteredRows = allRows.filter(row => {{
    const matchSearch = !search || String(row['품목']).toLowerCase().includes(search) || String(row['주요차별점']).toLowerCase().includes(search);
    const matchPos = !pos || row['당사포지션'] === pos;
    const matchCat = !cat || row['품목'] === cat;
    return matchSearch && matchPos && matchCat;
  }});
  currentPage = 1;
  renderTable();
}}

function sortTable(colIdx) {{
  if (sortCol === colIdx) sortAsc = !sortAsc;
  else {{ sortCol = colIdx; sortAsc = true; }}
  const keys = ['No','품목','당사단가(USD)','경쟁A국가','경쟁A단가','경쟁B국가','경쟁B단가','경쟁C국가','경쟁C단가','업계평균','당사포지션','MOQ','납기(일)','보증(년)','클레임률(%)','주요차별점','vs최저경쟁가(%)','vs업계평균(%)'];
  const key = keys[colIdx];
  filteredRows.sort((a, b) => {{
    const va = a[key], vb = b[key];
    const na = typeof va === 'number' ? va : parseFloat(va) || 0;
    const nb = typeof vb === 'number' ? vb : parseFloat(vb) || 0;
    return sortAsc ? na - nb : nb - na;
  }});
  renderTable();
}}

function renderTable() {{
  const start = (currentPage - 1) * PAGE_SIZE;
  const end = start + PAGE_SIZE;
  const pageRows = filteredRows.slice(start, end);

  const posBadge = (pos) => `<span class="pos-badge ${{pos}}">${{pos}}</span>`;
  const numFmt = (v) => typeof v === 'number' ? v.toLocaleString() : v;
  const pctFmt = (v) => {{
    if (v === '' || v === null || v === undefined) return '-';
    const n = parseFloat(v);
    if (isNaN(n)) return v;
    const color = n > 0 ? '#dc2626' : '#059669';
    return `<span style="color:${{color}};font-weight:600">${{n > 0 ? '+' : ''}}${{n}}%</span>`;
  }};

  document.getElementById('tableBody').innerHTML = pageRows.map(row => `
    <tr class="${{row['당사포지션'] === '프리미엄' ? 'premium-row' : row['당사포지션'] === '최저가' ? 'lowest-row' : ''}}">
      <td class="num">${{row['No']}}</td>
      <td>${{row['품목']}}</td>
      <td class="num"><strong>${{numFmt(row['당사단가(USD)'])}}</strong></td>
      <td>${{row['경쟁A국가']}} / <span style="color:#3b82f6">$${{numFmt(row['경쟁A단가'])}}</span></td>
      <td>${{row['경쟁B국가']}} / <span style="color:#10b981">$${{numFmt(row['경쟁B단가'])}}</span></td>
      <td>${{row['경쟁C국가']}} / <span style="color:#f59e0b">$${{numFmt(row['경쟁C단가'])}}</span></td>
      <td class="num">${{numFmt(row['업계평균'])}}</td>
      <td>${{posBadge(row['당사포지션'])}}</td>
      <td class="num">${{pctFmt(row['vs최저경쟁가(%)'])}}</td>
      <td class="num">${{pctFmt(row['vs업계평균(%)'])}}</td>
      <td class="num">${{row['클레임률(%)']}}</td>
      <td class="num">${{row['보증(년)']}}</td>
      <td class="num">${{row['납기(일)']}}</td>
      <td class="num">${{numFmt(row['MOQ'])}}</td>
      <td><span style="font-size:0.82rem;background:#f1f5f9;padding:2px 8px;border-radius:4px">${{row['주요차별점']}}</span></td>
    </tr>
  `).join('');

  document.getElementById('tableInfo').textContent = `전체 ${{allRows.length}}건 중 ${{filteredRows.length}}건 표시 (현재 ${{start+1}}-${{Math.min(end, filteredRows.length)}}건)`;

  // 페이지네이션
  const totalPages = Math.ceil(filteredRows.length / PAGE_SIZE);
  const pages = [];
  for (let i = 1; i <= totalPages; i++) {{
    pages.push(`<button class="page-btn ${{i === currentPage ? 'active' : ''}}" onclick="gotoPage(${{i}})">${{i}}</button>`);
  }}
  document.getElementById('pagination').innerHTML = pages.join('');
}}

function gotoPage(p) {{ currentPage = p; renderTable(); }}

function initTable() {{
  if (!document.getElementById('tableBody').innerHTML) renderTable();
}}

// CSV 다운로드
function exportCSV() {{
  const headers = ['No','품목','당사단가(USD)','경쟁A국가','경쟁A단가','경쟁B국가','경쟁B단가','경쟁C국가','경쟁C단가','업계평균','당사포지션','MOQ','납기(일)','보증(년)','클레임률(%)','주요차별점','vs최저경쟁가(%)','vs업계평균(%)'];
  const rows = [headers, ...filteredRows.map(r => headers.map(h => r[h] ?? ''))];
  const csv = '\uFEFF' + rows.map(r => r.map(v => `"${{v}}"`).join(',')).join('\\n');
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([csv], {{ type: 'text/csv;charset=utf-8' }}));
  a.download = '경쟁사가격비교분석.csv';
  a.click();
}}

// AI 인사이트 <br> 뒤 "반박 전략:" 텍스트를 들여쓰기 박스로 변환
document.querySelectorAll('.ai-content li').forEach(li => {{
  const parts = li.innerHTML.split(/<br[\\s]*[/]?>/i);
  if (parts.length < 2) return;
  const mainText = parts[0].trim();
  const subItems = parts.slice(1)
    .map(p => p.trim())
    .filter(p => p.length > 0)
    .map(p => `<div class="counter-strategy">${{p}}</div>`)
    .join('');
  li.innerHTML = mainText + subItems;
}});
</script>
</body>
</html>"""


def main():
    # CSV 파일 자동 탐색 (한글 파일명 대응)
    csv_candidates = list(Path(".").glob("*.CSV")) + list(Path(".").glob("*.csv"))
    if not csv_candidates:
        print("[ERROR] CSV 파일을 찾을 수 없습니다.")
        return
    csv_path = str(csv_candidates[0])

    print("=" * 50)
    print("  [경쟁사 가격 비교 분석 리포트 생성기]")
    print("=" * 50)
    print(f"  파일: {csv_path}")

    # 데이터 로드 및 분석
    df = load_csv(csv_path)
    print("[분석중] 데이터 처리 중...")
    analysis = analyze(df)

    print(f"  - 포지션 분포: {analysis['pos_counts']}")
    print(f"  - 카테고리: {len(analysis['cat_data'])}개")
    print(f"  - 차별점 유형: {len(analysis['diff_counts'])}개")

    # OpenAI 인사이트 (선택적)
    ai_content = ""
    if OPENAI_AVAILABLE:
        print("[AI] OpenAI 인사이트 생성 중...")
        ai_content = get_ai_insights(analysis)
        if ai_content:
            print("  - AI 인사이트 생성 완료")
    else:
        print("[INFO] OpenAI API 미설정 - 기본 분석으로 진행")

    # HTML 생성
    print("[HTML] 리포트 생성 중...")
    html = generate_html(analysis, ai_content)

    output_path = "report.html"
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html)

    print(f"\n[완료] 리포트 생성: {output_path}")
    print(f"  브라우저에서 {output_path} 파일을 열어 확인하세요.")


if __name__ == "__main__":
    main()
