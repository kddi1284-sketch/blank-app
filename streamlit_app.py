import streamlit as st

st.set_page_config(page_title='CINE HUB Super Fast', layout='wide')

# 세션 상태 초기화
if 'saved_films' not in st.session_state:
    st.session_state.saved_films = {
        157336: {'id': 157336, 'title': '인터스텔라', 'year': '2014', 'score': '8.6', 'color': '#112233', 'emoji': '🚀'},
        496243: {'id': 496243, 'title': '기생충', 'year': '2019', 'score': '8.5', 'color': '#223322', 'emoji': '🏠'}
    }
if 'active_film' not in st.session_state:
    st.session_state.active_film = None
if 'user_level' not in st.session_state:
    st.session_state.user_level = 'intermediate'
if 'main_nav' not in st.session_state:
    st.session_state.main_nav = '홈'

# 다크모드 및 인라인 포스터 스타일
st.markdown("""
<style>
.stApp { background-color: #101114; color: #f6f5f2; }
.poster-box {
    aspect-ratio: 2/3; border-radius: 8px; display: flex; flex-direction: column;
    justify-content: center; align-items: center; border: 1px solid #303238; margin-bottom: 10px;
}
.badge { background: #ff7366; color: white; padding: 3px 8px; border-radius: 4px; font-size: 11px; font-weight: bold; }
</style>
""", unsafe_allow_html=True)

st.title("🎬 CINE HUB V22")

# 1. 접근성 화면 모드
with st.expander("🎛️ 앱 UI 접근성 및 수준별 화면 모드 설정", expanded=False):
    c1, c2, c3 = st.columns(3)
    if c1.button("🌱 초보자 모드", use_container_width=True, type="primary" if st.session_state.user_level == 'beginner' else "secondary"):
        st.session_state.user_level = 'beginner'; st.rerun()
    if c2.button("🌿 중급자 모드", use_container_width=True, type="primary" if st.session_state.user_level == 'intermediate' else "secondary"):
        st.session_state.user_level = 'intermediate'; st.rerun()
    if c3.button("⚡ 고급자 모드", use_container_width=True, type="primary" if st.session_state.user_level == 'advanced' else "secondary"):
        st.session_state.user_level = 'advanced'; st.rerun()

# 2. 네비게이션
navs = ['홈', 'OTT 검색', '보관함', '수익 관리 (B2B)']
cols = st.columns(len(navs))
for idx, name in enumerate(navs):
    if cols[idx].button(name, use_container_width=True, type="primary" if st.session_state.main_nav == name else "secondary"):
        st.session_state.main_nav = name
        st.session_state.active_film = None
        st.rerun()

st.divider()

# 3. 메인 콘텐츠
if st.session_state.active_film:
    m = st.session_state.active_film
    if st.button("← 목록으로 돌아가기"):
        st.session_state.active_film = None; st.rerun()
    
    st.header(m['title'])
    st.write(f"평점: ★ {m['score']} | 개봉: {m['year']}")
    
    if m['id'] == 157336:
        st.markdown('<span class="badge">🥽 VR 360° 시청 지원</span>', unsafe_allow_html=True)
        st.subheader("🛒 영화 속 아이템 & PPL 커머스")
        st.info("⌚ 해밀턴 카키 필드 머피 오토 - 1,450,000원")
    
    st.divider()
    c1, c2 = st.columns([3, 1])
    code = f"CH-89A{m['id']%1000}"
    c1.text_input("🔗 전용 공유 링크/코드", value=f"https://cinehub.app/share?code={code}")
    if c2.button("📋 코드 복사"):
        st.toast("코드가 복사되었습니다!", icon="✅")

elif st.session_state.main_nav == '홈':
    st.subheader("오늘의 추천 영화")
    cols = st.columns(2)
    films = list(st.session_state.saved_films.values())
    for idx, f in enumerate(films):
        with cols[idx]:
            # 로컬 인라인 HTML/CSS 포스터 생성 (외부 이미지 로딩 0초)
            st.markdown(f"""
            <div class="poster-box" style="background-color: {f['color']};">
                <span style="font-size: 50px;">{f['emoji']}</span>
                <span style="font-weight: bold; font-size: 18px; margin-top: 8px;">{f['title']}</span>
            </div>
            """, unsafe_allow_html=True)
            if st.button("상세보기 & PPL 굿즈", key=f"btn_{f['id']}", use_container_width=True):
                st.session_state.active_film = f; st.rerun()

elif st.session_state.main_nav == 'OTT 검색':
    st.subheader("💡 내 찜 목록 기반 최적 OTT 전환 (CPA)")
    st.warning("안내: 아래 링크로 가입 시 CINE HUB에 소정의 CPA 수수료가 지급됩니다.")
    st.link_button("🔗 넷플릭스 이동 및 가입 (2개 커버)", "https://netflix.com")
    st.link_button("🔗 티빙 이동 및 가입 (1개 커버)", "https://tving.com")

elif st.session_state.main_nav == '보관함':
    st.subheader("내 보관함 목록")
    for f in st.session_state.saved_films.values():
        st.write(f"• {f['title']} (★ {f['score']})")

elif st.session_state.main_nav == '수익 관리 (B2B)':
    st.subheader("📊 비식별 행동 데이터 B2B 리포트")
    st.metric("월간 B2B 리포트 구독 수", "24 건 / 월")
    st.metric("예상 월 B2B 매출액", "₩ 60,000,000")
    st.bar_chart({"SF/판타지": 4.2, "스릴러": 3.8, "애니": 4.9})
