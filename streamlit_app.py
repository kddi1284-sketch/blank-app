import os
import html
import random
import sqlite3
import hashlib
import secrets
import hmac
import re
import json
import time
from pathlib import Path
from contextlib import contextmanager
from datetime import date, datetime, timezone, timedelta
from urllib.parse import quote, urlencode, urlsplit, parse_qs
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import SimpleCookie
import threading
import base64
import streamlit as st
import requests
from concurrent.futures import ThreadPoolExecutor, Future
from collections import OrderedDict

# 1. 페이지 설정 및 세션 상태 초기화
st.set_page_config(page_title='CINE HUB V22 | Full Integrated Edition', layout='wide', initial_sidebar_state='collapsed')

if 'user_level' not in st.session_state:
    st.session_state.user_level = 'intermediate'

BASE = 'https://api.themoviedb.org/3'
IMG = 'https://image.tmdb.org/t/p/'
LANGS = {'한국어':'ko-KR','English':'en-US','日本語':'ja-JP','中文':'zh-CN'}
COUNTRIES = {'KR':('한국','Korea','韓国','韩国'),'US':('미국','USA','米国','美国'),'JP':('일본','Japan','日本','日本'),'GB':('영국','UK','英国','英国'),'FR':('프랑스','France','フランス','法国')}
GENRES = {28:('액션','Action','アクション','动作'),12:('모험','Adventure','冒険','冒险'),16:('애니메이션','Animation','アニメ','动画'),35:('코미디','Comedy','コメディ','喜剧'),80:('범죄','Crime','犯罪','犯罪'),18:('드라마','Drama','ドラマ','剧情'),14:('판타지','Fantasy','ファンタジー','奇幻'),27:('공포','Horror','ホラー','恐怖'),9648:('미스터리','Mystery','ミステリー','悬疑'),10749:('로맨스','Romance','恋愛','爱情'),878:('SF','Sci-fi','SF','科幻'),53:('스릴러','Thriller','スリラー','惊悚')}
NAV = [('home','홈','Home','ホーム','首页'),('chart','영화 차트','Charts','ランキング','榜单'),('explore','장르 탐색','Explore','ジャンル','探索'),('upcoming','공개 예정','Coming soon','公開予定','即将上映'),('reviews','평점·리뷰','Reviews','レビュー','影评'),('ott','OTT 검색 (CPA)','Where to watch','配信検索','播放平台'),('taste','감상 플랜','Watch plan','鑑賞プラン','观影計画'),('library','보관함','My list','マイリスト','收藏'),('business','수익 관리 (B2B)','Revenue planning','収益管理','收益管理')]

DEMO_RAW = [
    (157336,'인터스텔라','Interstellar','2014','US',[878,18],8.6,'/gEU2QniE6E77NI61CU6MvlId7St.jpg','/xJHokMbljvjADYdit5fK5VQsXEG.jpg','인류의 새로운 터전을 찾아 우주로 떠난 탐사대. 시간과 공간을 넘어 이어지는 가족의 이야기.', True, "해밀턴 카키 필드 머피 오토", "1,450,000원", "https://www.hamiltonwatch.com"),
    (496243,'기생충','Parasite','2019','KR',[18,53],8.5,'/7BsvSuDQuoqhWmU2fL7W2GOcZHU.jpg','/TU9NIjwzjoKPwQHoHshkFcQUCG.jpg','서로 다른 두 가족의 만남이 예기치 않은 사건으로 이어진다.', False, "짜파구리 명품 조리 세트", "24,900원", "https://www.nongshim.com"),
    (155,'다크 나이트','The Dark Knight','2008','US',[28,80],8.5,'/qJ2tW6WMUDux911r6m7haRef0WH.jpg','/hqkIcbrOHL86UncnHIsHVcVmzue.jpg','고담시의 질서와 정의를 둘러싼 이야기.', True, "배트모빌 1:18 다이캐스트 피규어", "189,000원", "https://mouldking.com"),
    (372058,'너의 이름은.','君の名は。','2016','JP',[16,10749],8.5,'/q719jXXEzOoYaps6babgKnONONX.jpg','/dIWwZW7dJJtqC6CgWzYkNVKIUm8.jpg','서로의 일상을 경험하게 된 두 사람이 인연을 찾아간다.', False, "미츠하의 매듭실 팔찌 피규어 한정판", "35,000원", "https://toho.co.jp"),
    (129,'센과 치히로의 행방불명','千と千尋の神隠し','2001','JP',[16,14],8.5,'/39wmItIWsg5sZMyRUHLkBg8tzsC.jpg','/bA8q7q9399SydN5YmN0x2p0g7g0.jpg', '낯선 세계에 들어선 치히로가 가족과 일상을 되찾기 위해 모험한다.', True, "가오나시 저금통 자동 피규어", "42,000원", "https://ghibli.jp"),
    (670,'올드보이','Oldboy','2003','KR',[53,9648],8.2,'/pWDtjs568ZfOTMbURQBYuT4Qxka.jpg','','오랜 시간 갇혀 있던 남자가 자신을 둘러싼 미스터리를 추적한다.', False, "장도리 레플리카 한정판 패키지", "79,000원", "https://cjent.com"),
    (122906,'어바웃 타임','About Time','2013','GB',[10749,18],7.9,'/iR1bVfURbN7r1C46WHFbwCkVve.jpg','','시간을 되돌릴 수 있는 능력을 통해 일상의 의미를 발견한다.', False, "메리 웨딩 레드 드레스 디자인 굿즈", "120,000원", "https://universalpictures.com"),
    (101,'레옹','Léon','1994','FR',[28,18],8.3,'/yI6X2cCM5YPJtxMhUd3dPGqDAhw.jpg','','서로 다른 두 사람의 만남과 변화에 관한 이야기.', True, "마틸다 초커 & 화분 키트", "29,000원", "https://gaumont.fr"),
]

def demo_catalog():
    # 포스터 백업 처리 로직 추가 (URL 엑스박스 방지)
    backup_posters = {
        157336: "https://m.media-amazon.com/images/M/MV5BZjdkOTU3MDktN2IxOS00OGEyLWFmMjktY2FiMmZkNWIyODZiXkEyXkFqcGdeQXVyMTMxODk2OTU@._V1_.jpg",
        129: "https://m.media-amazon.com/images/M/MV5BMjlmZmI5MDctTIyOS00YjFlLTgyNDktMTMzYjhiNDhlMGU7XkEyXkFqcGdeQXVyMTMxODk2OTU@._V1_.jpg"
    }
    
    catalog = []
    for i,ko,en,y,c,g,s,p,b,o,vr,pn,pp,pl in DEMO_RAW:
        poster_url = backup_posters.get(i, f"https://image.tmdb.org/t/p/w500{p}")
        catalog.append(dict(
            id=i, title=ko, original_title=en,
            original_language={'KR':'ko','JP':'ja','FR':'fr'}.get(c,'en'),
            release_date=y, origin_country=[c], genre_ids=g, vote_average=s,
            poster_path=poster_url if poster_url.startswith('http') else p,
            backdrop_path=b, overview=o, is_vr=vr, ppl_name=pn, ppl_price=pp, ppl_link=pl,
            _demo=True
        ))
    return catalog

st.markdown("""
<style>
/* 기본 앱 바탕색 */
.stApp { background-color: #101114; color: #f6f5f2; font-family: Pretendard, sans-serif; }

/* 선택 안 된 버튼 (Secondary Button): 어두운 회색 배경 + 선명한 흰색 글씨 */
.stApp button[kind="secondary"] {
    background-color: #1f2229 !important;
    color: #ffffff !important;
    border: 1px solid #363a45 !important;
    font-weight: 600 !important;
}
.stApp button[kind="secondary"]:hover {
    background-color: #2b2f3a !important;
    color: #ff7366 !important;
    border-color: #ff7366 !important;
}

/* 선택된 버튼 (Primary Button): 포인트 붉은색/체리색 배경 + 흰색 글씨 */
.stApp button[kind="primary"] {
    background-color: #d9383a !important;
    color: #ffffff !important;
    border: none !important;
    font-weight: bold !important;
}

/* 뱃지 및 카드 스타일 */
.badge-vr { background: linear-gradient(135deg, #8a2be2, #4a00e0); color: white; padding: 4px 10px; border-radius: 4px; font-size: 11px; font-weight: bold; }
.badge-ppl { background: #ff7366; color: white; padding: 3px 8px; border-radius: 4px; font-size: 11px; font-weight: bold; }
.card-ppl { background: #1b1d22; border: 1px solid #303238; border-radius: 10px; padding: 16px; margin-top: 15px; }
</style>
""", unsafe_allow_html=True)

st.title("🎬 CINE HUB V22")
st.caption("THE WORLD OF FILM & ANIME DISCOVERY — FULL INTEGRATED EDITION")

with st.expander("🎛️ UI 접근성 및 사용자 수준별 모드 설정 (Beginner / Intermediate / Advanced)", expanded=False):
    c1, c2, c3 = st.columns(3)
    if c1.button("🌱 초보자 모드", use_container_width=True, type="primary" if st.session_state.user_level == 'beginner' else "secondary"):
        st.session_state.user_level = 'beginner'; st.rerun()
    if c2.button("🌿 중급자 모드", use_container_width=True, type="primary" if st.session_state.user_level == 'intermediate' else "secondary"):
        st.session_state.user_level = 'intermediate'; st.rerun()
    if c3.button("⚡ 고급자 모드", use_container_width=True, type="primary" if st.session_state.user_level == 'advanced' else "secondary"):
        st.session_state.user_level = 'advanced'; st.rerun()

if 'main_nav' not in st.session_state:
    st.session_state.main_nav = '홈'
if 'active_film' not in st.session_state:
    st.session_state.active_film = None
if 'saved_films' not in st.session_state:
    st.session_state.saved_films = {m['id']: m for m in demo_catalog()[:2]}
if 'seen_films' not in st.session_state:
    st.session_state.seen_films = {}

nav_names = [n[1] for n in NAV]
cols = st.columns(len(nav_names))
for idx, name in enumerate(nav_names):
    if cols[idx].button(name, use_container_width=True, type="primary" if st.session_state.main_nav == name else "secondary"):
        st.session_state.main_nav = name
        st.session_state.active_film = None
        st.rerun()

st.divider()

if st.session_state.active_film:
    m = st.session_state.active_film
    if st.button("← 목록으로 돌아가기"):
        st.session_state.active_film = None; st.rerun()
    
    col1, col2 = st.columns([1, 2.5])
    with col1:
        st.image(f['poster_path'] if str(f['poster_path']).startswith('http') else f"https://image.tmdb.org/t/p/w342{f['poster_path']}", use_container_width=True)
    with col2:
        st.header(m['title'])
        st.caption(f"원제: {m.get('original_title','')} | 개봉: {m['release_date']} | 평점: ★ {m['vote_average']}")
        
        if m.get('is_vr'):
            st.markdown('<span class="badge-vr">🥽 VR 360° IMMERSIVE VIEW SUPPORTED</span>', unsafe_allow_html=True)
            st.write("")
        
        st.write(m.get('overview',''))
        
        if m.get('ppl_name'):
            st.markdown(f"""
            <div class="card-ppl">
                <span class="badge-ppl">🛒 영화 속 공식 PPL & 아이템 커머스</span>
                <h4 style="margin-top:10px; color:#ffffff;">{m['ppl_name']}</h4>
                <p style="color:#ff7366; font-size:18px; font-weight:bold;">판매가: {m['ppl_price']}</p>
            </div>
            """, unsafe_allow_html=True)
            st.link_button(f"🛍️ {m['ppl_name']} 공식 스토어에서 구매하기", m.get('ppl_link','https://google.com'))
            
        st.divider()
        st.subheader("🔗 고유 관람 가이드 & 보관함 공유 코드")
        share_code = f"CH-SHARE-{m['id']}-2026"
        c_a, c_b = st.columns([3, 1])
        c_a.text_input("공유 URL 코드", value=f"https://cinehub.app/view?code={share_code}", label_visibility="collapsed")
        if c_b.button("📋 코드 복사"):
            st.toast(f"공유 코드 ({share_code})가 클립보드에 복사되었습니다!", icon="✅")

elif st.session_state.main_nav == '홈':
    st.subheader("🔥 오늘의 핫 픽 & 추천 영화")
    films = demo_catalog()
    cols = st.columns(4)
    for idx, f in enumerate(films):
        with cols[idx % 4]:
            st.image(f['poster_path'] if str(f['poster_path']).startswith('http') else f"https://image.tmdb.org/t/p/w342{f['poster_path']}", use_container_width=True)
            st.markdown(f"**{f['title']}** (★ {f['vote_average']})")
            if f.get('is_vr'):
                st.markdown('<span class="badge-vr">🥽 VR 지원</span>', unsafe_allow_html=True)
            if st.button("상세보기 & PPL 굿즈", key=f"btn_home_{f['id']}", use_container_width=True):
                st.session_state.active_film = f; st.rerun()

elif st.session_state.main_nav == '영화 차트':
    st.subheader("🏆 CINE HUB 실시간 영화 차트 (TOP 8)")
    films = sorted(demo_catalog(), key=lambda x: x['vote_average'], reverse=True)
    for idx, f in enumerate(films):
        col_a, col_b, col_c = st.columns([1, 4, 1.5])
        with col_a:
            st.markdown(f"### NO. {idx+1}")
        with col_b:
            st.markdown(f"**{f['title']}** ({f['release_date'][:4]})")
            st.caption(f"평점: ★ {f['vote_average']} | 개봉: {f['release_date']}")
        with col_c:
            if st.button("상세보기", key=f"chart_btn_{f['id']}", use_container_width=True):
                st.session_state.active_film = f; st.rerun()

elif st.session_state.main_nav == '장르 탐색':
    st.subheader("🔍 장르별 영화 탐색")
    
    # 1. 장르 선택 버튼 필터 (세션 상태 유지)
    if 'selected_genre' not in st.session_state:
        st.session_state.selected_genre = '전체'
        
    genre_options = ["전체", "SF/판타지", "드라마/스릴러", "애니메이션", "액션/모험"]
    g_cols = st.columns(len(genre_options))
    for g_idx, g_name in enumerate(genre_options):
        if g_cols[g_idx].button(g_name, key=f"g_btn_{g_idx}", use_container_width=True, 
                                type="primary" if st.session_state.selected_genre == g_name else "secondary"):
            st.session_state.selected_genre = g_name
            st.rerun()
            
    st.caption(f"현재 선택된 장르: **{st.session_state.selected_genre}**")
    st.divider()
    
    # 2. 장르별 필터링 로직
    films = demo_catalog()
    if st.session_state.selected_genre == "SF/판타지":
        films = [f for f in films if 878 in f['genre_ids'] or 14 in f['genre_ids']]
    elif st.session_state.selected_genre == "드라마/스릴러":
        films = [f for f in films if 18 in f['genre_ids'] or 53 in f['genre_ids']]
    elif st.session_state.selected_genre == "애니메이션":
        films = [f for f in films if 16 in f['genre_ids']]
    elif st.session_state.selected_genre == "액션/모험":
        films = [f for f in films if 28 in f['genre_ids'] or 12 in f['genre_ids']]
        
    # 3. 필터링된 결과 화면 출력
    if not films:
        st.info("해당 장르에 속한 추천 영화가 없습니다.")
    else:
        cols = st.columns(3)
        for idx, f in enumerate(films):
            with cols[idx % 3]:
                st.image(f['poster_path'] if str(f['poster_path']).startswith('http') else f"https://image.tmdb.org/t/p/w342{f['poster_path']}", use_container_width=True)
                st.markdown(f"**{f['title']}** (★ {f['vote_average']})")
                if st.button("상세보기 & PPL", key=f"exp_btn_{f['id']}", use_container_width=True):
                    st.session_state.active_film = f; st.rerun()
                
elif st.session_state.main_nav == '공개 예정':
    st.subheader("📅 개봉 및 방영 예정 캘린더")
    st.info("2026년 하반기 CINE HUB 개봉 예정작 트렌드 라인업입니다.")
    upcoming = [
        {"title": "아바타 3: 불과 재", "date": "2026-12-18", "type": "극장 개봉"},
        {"title": "어벤져스: 도둠스데이", "date": "2026-11-01", "type": "극장 개봉"},
        {"title": "체인소 맨 극장판: 레제편", "date": "2026-10-15", "type": "애니 극장판"}
    ]
    for item in upcoming:
        st.markdown(f"• **{item['title']}** ({item['type']}) — 개봉예정일: `{item['date']}`")

elif st.session_state.main_nav == '평점·리뷰':
    st.subheader("💬 관람객 실시간 평가 및 평점")
    for f in demo_catalog()[:3]:
        with st.expander(f"{f['title']} — 평점 ★ {f['vote_average']}"):
            st.write(f"관람평: {f['overview']}")
            st.button("공감해요 👍", key=f"rev_{f['id']}")

elif st.session_state.main_nav == 'OTT 검색 (CPA)':
    st.subheader("💡 내 찜 목록 기반 최적 OTT 전환 (CPA Affiliate)")
    st.write("CINE HUB 찜 목록 데이터를 기반으로 가장 효율적인 OTT 가입 조합을 추천합니다.")
    st.warning("안내: 아래 파트너사 링크를 통해 신규 가입 시 CINE HUB에 소정의 CPA 수수료가 지급됩니다.")
    st.markdown("""
    * **넷플릭스 (Netflix)**: 찜 목록 3개 커버 가능 -> [🔗 넷플릭스 이동 및 30일 시작](https://netflix.com)
    * **티빙 (TVING)**: 찜 목록 2개 커버 가능 -> [🔗 티빙 구독권 가입하기](https://tving.com)
    * **라프텔 (LAFTEL)**: 애니메이션 전용 커버 -> [🔗 라프텔 멤버십 시작](https://laftel.net)
    """)

elif st.session_state.main_nav == '감상 플랜':
    st.subheader("🗺️ 프랜차이즈 및 월별 정주행 로드맵")
    st.write("드래곤볼, 귀멸의 칼날, 에반게리온 등 대형 시리즈의 입문 경로를 지원합니다.")
    st.success("✅ 현재 보유 보관함 기반 시청 순서 100% 최적화 완료")

elif st.session_state.main_nav == '보관함':
    st.subheader("내 영화 보관함")
    if not st.session_state.saved_films:
        st.write("보관함에 저장된 영화가 없습니다.")
    else:
        for f in st.session_state.saved_films.values():
            st.write(f"• **{f['title']}** ({f['release_date']}) - 평점 ★ {f['vote_average']}")

elif st.session_state.main_nav == '수익 관리 (B2B)':
    st.subheader("📊 비식별 행동 데이터 B2B 리포트 & 수익 시뮬레이터")
    st.caption("CINE HUB 유저들의 비식별 검색/찜 트렌드 데이터를 기반으로 한 B2B 솔루션 리포트입니다.")
    
    m1, m2, m3 = st.columns(3)
    m1.metric("월간 B2B 리포트 구독 수", "38 건 / 월", "+4 건")
    m2.metric("CPA 전환 예상 수익", "₩ 14,250,000", "+12%")
    m3.metric("PPL 커머스 중개 수수료", "₩ 8,900,000", "+8.5%")
    
    st.write("#### 📈 선호 장르별 B2B 데이터 트렌드 차트")
    categories = ['SF/판타지', '스릴러', '애니메이션', '드라마', '액션']
    values = [45, 30, 60, 25, 40]
    chart_data = dict(zip(categories, values))
    st.bar_chart(chart_data)

else:
    st.subheader(f"📌 {st.session_state.main_nav}")
    st.write("선택하신 메뉴의 패널이 정상적으로 연결되어 있습니다.")
