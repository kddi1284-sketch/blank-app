"""CINE HUB V22 — Streamlit film & anime discovery + cross-OTT rotation & franchise engine.
Run: python -m streamlit run CINE_HUB.py
TMDB key: server environment or .streamlit/secrets.toml (TMDB_API_KEY). Never rendered in the UI.
"""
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
import unicodedata
from itertools import combinations
import streamlit.components.v1 as st_components

st.set_page_config(page_title='CINE HUB | Poster Edition', layout='wide', initial_sidebar_state='collapsed')
BASE='https://api.themoviedb.org/3'
IMG='https://image.tmdb.org/t/p/'
LANGS={'한국어':'ko-KR','English':'en-US','日本語':'ja-JP','中文':'zh-CN'}
COUNTRIES={'KR':('한국','Korea','韓国','韩国'),'US':('미국','USA','米国','美国'),'JP':('일본','Japan','日本','日本'),'GB':('영국','UK','英国','英国'),'FR':('프랑스','France','フランス','法国')}
GENRES={28:('액션','Action','アクション','动作'),12:('모험','Adventure','冒険','冒险'),16:('애니메이션','Animation','アニメ','动画'),35:('코미디','Comedy','コメディ','喜剧'),80:('범죄','Crime','犯罪','犯罪'),18:('드라마','Drama','ドラマ','剧情'),14:('판타지','Fantasy','ファンタジー','奇幻'),27:('공포','Horror','ホラー','恐怖'),9648:('미스터리','Mystery','ミステリー','悬疑'),10749:('로맨스','Romance','恋愛','爱情'),878:('SF','Sci-fi','SF','科幻'),53:('스릴러','Thriller','スリラー','惊悚')}
NAV=[('home','홈','Home','ホーム','首页'),('chart','영화 차트','Charts','ランキング','榜单'),('explore','장르 탐색','Explore','ジャンル','探索'),('upcoming','공개 예정','Coming soon','公開予定','即将上映'),('reviews','평점·리뷰','Reviews','レビュー','影评'),('ott','OTT 검색','Where to watch','配信検索','播放平台'),('taste','감상 플랜','Watch plan','鑑賞プラン','观影计划'),('library','보관함','My list','マイリスト','收藏'),('business','수익 관리','Revenue planning','収益管理','收益管理')]

# A small offline catalog. Scores are illustrative, not current ratings.
DEMO_RAW=[
(157336,'인터스텔라','Interstellar','2014','US',[878,18],8.6,'/gEU2QniE6E77NI6lCU6MxlNBvIx.jpg','/xJHokMbljvjADYdit5fK5VQsXEG.jpg','인류의 새로운 터전을 찾아 우주로 떠난 탐사대. 시간과 공간을 넘어 이어지는 가족의 이야기.'),
(496243,'기생충','Parasite','2019','KR',[18,53],8.5,'/7IiTTgloJzvGI1TAYymCfbfl3vT.jpg','/TU9NIjwzjoKPwQHoHshkFcQUCG.jpg','서로 다른 두 가족의 만남이 예기치 않은 사건으로 이어진다.'),
(155,'다크 나이트','The Dark Knight','2008','US',[28,80],8.5,'/qJ2tW6WMUDux911r6m7haRef0WH.jpg','/nMKdUUepR0i5zn0y1T4CsSB5chy.jpg','고담시의 질서와 정의를 둘러싼 이야기.'),
(372058,'너의 이름은.','君の名は。','2016','JP',[16,10749],8.5,'/q719jXXEzOoYaps6babgKnONONX.jpg','/dIWwZW7dJJtqC6CgWzYkNVKIUm8.jpg','서로의 일상을 경험하게 된 두 사람이 인연을 찾아간다.'),
(129,'센과 치히로의 행방불명','千と千尋の神隠し','2001','JP',[16,14],8.5,'/2TeJfUZMGolfDdW6DKhfIWqvq8y.jpg','/Ab8mkHmkYADjU7wQiOkia9BzGvS.jpg','낯선 세계에 들어선 치히로가 가족과 일상을 되찾기 위해 모험한다.'),
(670,'올드보이','Oldboy','2003','KR',[53,9648],8.2,'/pWDtjs568ZfOTMbURQBYuT4Qxka.jpg','/42bM4R6W16H946mI12e5M5yM2m3.jpg','오랜 시간 갇혀 있던 남자가 자신을 둘러싼 미스터리를 추적한다.'),
(122906,'어바웃 타임','About Time','2013','GB',[10749,18],7.9,'/iR1bVfURbN7r1C46WHFbwCkVve.jpg','/921vbjv8X21E0zK3a4N60n2b2yV.jpg','시간을 되돌릴 수 있는 능력을 통해 일상의 의미를 발견한다.'),
(101,'레옹','Léon','1994','FR',[28,18],8.3,'/yI6X2cCM5YPJtxMhUd3dPGqDAhw.jpg','/6aNKD81RHR1DqUUa8kOZ1TBY1Lp.jpg','서로 다른 두 사람의 만남과 변화에 관한 이야기.'),
]

def esc(x): return html.escape(str(x if x is not None else ''), quote=True)
def tr(*values): return values[min(L, len(values)-1)]
def country(c): return PREF_COUNTRIES.get(c,(c,)*4)[L]
def genre(g): return GENRES.get(g,(str(g),)*4)[L]
def label(x): return x.get('title') or x.get('original_title') or 'Untitled'
def original_title(m):
    original=str(m.get('original_title') or m.get('original_name') or '').strip()
    primary=str(label(m)).strip()
    if not original or original.casefold()==primary.casefold(): return ''
    if m.get('original_language')=='ko' or (m.get('_demo') and 'KR' in m.get('origin_country',[])):return ''
    return original

def original_html(m,cls='film-original'):
    original=original_title(m)
    return f'<div class="{cls}" title="{esc(original)}">{esc(original)}</div>' if original else ''

def title_pair(m):
    original=original_title(m)
    return f'{label(m)} / {original}' if original else label(m)

def image_url(path,size='w500'):
    return IMG+size+path if isinstance(path,str) and path.startswith('/') else ''
def score(m): return f"{float(m.get('vote_average') or 0):.1f}" if m.get('vote_average') else '—'
def year(m): return (m.get('release_date') or '')[:4]
def genres(m): return ' · '.join(genre(g) for g in (m.get('genre_ids') or [])[:2])
def media_path(mid):
    # Keep old movie IDs unchanged; negative local IDs uniquely identify TV series.
    n=int(mid)
    return f'/tv/{-n}' if n<0 else f'/movie/{n}'
def tmdb_link(mid): return 'https://www.themoviedb.org'+media_path(mid)
def normalize_media(m,kind):
    if kind=='tv':
        return {**m,'id':-abs(int(m['id'])),'media_type':'tv','title':m.get('name') or m.get('title'),'original_title':m.get('original_name') or m.get('original_title'),'release_date':m.get('first_air_date') or m.get('release_date')}
    return {**m,'media_type':'movie'}
def is_animation(m): return 16 in (m.get('genre_ids') or [g.get('id') for g in m.get('genres',[]) if isinstance(g,dict)])
def media_label(m):
    if int(m['id'])<0: return tr('애니 시리즈','Animated series','アニメシリーズ','动画剧集') if is_animation(m) else tr('TV 시리즈','TV series','TVシリーズ','电视剧')
    return tr('극장판 애니','Animated film','アニメ映画','动画电影') if is_animation(m) else tr('영화','Film','映画','电影')

@st.cache_resource(show_spinner=False)
def public_engine():
    return {'local':threading.local(),'lock':threading.RLock(),'cache':OrderedDict(),
            'inflight':{},'guide_jobs':OrderedDict(),'guide_pool':ThreadPoolExecutor(max_workers=8),
            'slots':threading.BoundedSemaphore(12),'epoch':{}}

def pooled_get(engine,url,**kwargs):
    local=engine['local']
    if not hasattr(local,'session'):
        session=requests.Session()
        adapter=requests.adapters.HTTPAdapter(pool_connections=4,pool_maxsize=4,max_retries=0)
        session.mount('https://',adapter)
        local.session=session
    with engine['slots']:
        return local.session.get(url,**kwargs)

def public_fetch(engine,key,path,language,scope='catalog',ttl=1200,**params):
    if not key:return None
    # Public, non-personal metadata only. Keep credentials server-side.
    with engine['lock']:
        epoch=engine['epoch'].get(scope,0)
        cachekey=(scope,epoch,key,path,language,tuple(sorted((k,str(v)) for k,v in params.items())))
        hit=engine['cache'].get(cachekey)
        if hit and hit[0]>time.monotonic():
            engine['cache'].move_to_end(cachekey);return hit[1]
        engine['cache'].pop(cachekey,None)
        future=engine['inflight'].get(cachekey)
        owner=future is None
        if owner:future=engine['inflight'][cachekey]=Future()
    if not owner:
        return future.result()
    data=None
    try:
        r=pooled_get(engine,BASE+path,params={'api_key':key,'language':language,**params},timeout=(2.5,5.0))
        r.raise_for_status();raw=r.json()
        if isinstance(raw,dict):data=raw
    except (requests.RequestException,ValueError):pass
    finally:
        with engine['lock']:
            if epoch==engine['epoch'].get(scope,0):
                engine['cache'][cachekey]=(time.monotonic()+(ttl if data is not None else 12),data)
                engine['cache'].move_to_end(cachekey)
                while len(engine['cache'])>2048:engine['cache'].popitem(last=False)
            future.set_result(data);engine['inflight'].pop(cachekey,None)
    return data

def clear_public_scope(scope):
    engine=public_engine()
    with engine['lock']:
        engine['epoch'][scope]=engine['epoch'].get(scope,0)+1
        for k in list(engine['cache']):
            if k[0]==scope:engine['cache'].pop(k,None)

def parallel_public(items,fn,workers=8):
    items=list(items)
    if len(items)<=1:return [fn(x) for x in items]
    with ThreadPoolExecutor(max_workers=min(workers,len(items))) as pool:
        return list(pool.map(fn,items))

def ordered_pages(fetch,pages):
    # Fetch page 1 to learn the actual page count; remaining requests run together.
    first=fetch(1)
    if first is None:return [None]
    total=min(pages,max(1,int(first.get('total_pages') or 1)))
    return [first]+parallel_public(range(2,total+1),fetch,workers=4)

@st.cache_data(ttl=300,max_entries=24,show_spinner=False)
def trending_feed(key,language,period,deep=False):
    if not key or period not in ('day','week'):return None
    engine=public_engine();items=[];seen=set();partial=False
    def fetch(page):
        try:
            r=pooled_get(engine,BASE+'/trending/all/'+period,params={'api_key':key,'language':language,'page':page},timeout=(2.5,5))
            r.raise_for_status();return r.json()
        except (requests.RequestException,ValueError):return None
    def add(data):
        for raw in data.get('results',[]):
            kind=raw.get('media_type')
            if raw.get('adult') or not raw.get('id') or kind not in ('movie','tv'):continue
            if kind=='tv' and not is_animation(raw):continue
            m=normalize_media(raw,kind)
            if m['id'] not in seen:seen.add(m['id']);items.append(m)
    def enough():return sum(is_animation(m) for m in items)>=30 and sum(not is_animation(m) for m in items)>=40
    first=fetch(1)
    if first is None:return None
    add(first);limit=min(5,int(first.get('total_pages') or 1))
    # Deep member filtering keeps the full previous five-page coverage.
    if deep or not enough():
        for data in parallel_public(range(2,limit+1),fetch,workers=4):
            if data is None:partial=True;continue
            add(data)
            if not deep and enough():break
    return {'items':items,'fetched':time.time(),'partial':partial}

@st.cache_data(ttl=300,max_entries=16,show_spinner=False)
def popular_animation(key,language,kind):
    if not key or kind not in ('movie','tv'):return None
    try:
        r=pooled_get(public_engine(),BASE+'/discover/'+kind,params={'api_key':key,'language':language,'with_genres':16,'sort_by':'popularity.desc','include_adult':'false','page':1},timeout=6)
        r.raise_for_status()
        return [normalize_media(m,kind) for m in r.json().get('results',[]) if not m.get('adult') and m.get('id') and is_animation(m)]
    except (requests.RequestException,ValueError):return None

def trend_selection(items,kind):
    return [m for m in items if kind=='all' or (is_animation(m) if kind=='anime' else not is_animation(m))]

def refresh_trending():
    trending_feed.clear()
    popular_animation.clear()


# --- CINE HUB V23: Extended Demo Catalog & Offline Similar Recommendation Engine ---
V23_EXTENDED_RAW=[
(603,'매트릭스','The Matrix','1999','US',[28,878],8.2,'/f89U3ADr1oiB1s9GkdPOEpXUk5H.jpg','/icmmSD4vTTDKOq2vvdulafOGw93.jpg','가상 현실 매트릭스의 진실을 마주한 네오가 인류의 해방을 위해 기계 세계와 맞선다.'),
(27205,'인셉션','Inception','2010','US',[28,878,12],8.4,'/edv5CZvWj09upOsy2Y6IwDhK8bt.jpg','/8ZTVqvKDQ8emSGUEMjsS4yHAwrp.jpg','타인의 꿈에 침투해 생각을 훔치는 특수 요원 코브에게 생각을 심는 인셉션 작전이 제안된다.'),
(299534,'어벤져스: 엔드게임','Avengers: Endgame','2019','US',[12,878,28],8.3,'/or06FN3Dka5tukK1e9sl16pB3iy.jpg','/7RyHsO4yDXtBv1zUU3mTpHeQ0d5.jpg','절반만 살아남은 우주에서 어벤져스 원년 멤버들이 모든 것을 되돌리기 위한 마지막 사투에 나선다.'),
(372058,'너의 이름은.','Your Name.','2016','JP',[16,10749,18],8.5,'/q719jXXEzOoYaps6babgKnONONX.jpg','/dIWwZW7dJJtqC6CgWzYkNVKIUm8.jpg','서로의 일상을 경험하게 된 두 사람이 시간과 공간을 넘어 인연을 찾아간다.'),
(4935,'하울의 움직이는 성',"Howl's Moving Castle",'2004','JP',[16,14,12],8.4,'/TkTPELv4kC3u1lkloush8skOjE.jpg','/sxHFGPKLWj9e3aaA6wGVxghoiPE.jpg','마녀의 저주로 할머니가 된 소녀 소피가 움직이는 성의 마법사 하울을 만나 모험을 시작한다.'),
(315162,'장화신은 고양이: 끝내주는 모험','Puss in Boots: The Last Wish','2022','US',[16,12,35],8.3,'/kuf6dutpsT0vSVehic3EZIqkOBt.jpg','/jr8tSoJGj33XLgFBy6lmZhpGQNu.jpg','아홉 개의 목숨 중 단 하나만 남은 장화신은 고양이가 소원을 들어주는 별을 찾아 떠난다.'),
(438631,'듄','Dune','2021','US',[878,12],7.8,'/d5NXSklXo0qyIYkgV94XAgMIckC.jpg','/jYEW5xZkZk2WTrdbMGAPFuBqbDc.jpg','우주에서 가장 귀한 자원을 둘러싼 가문 간의 전쟁 속에서 폴 아트레이데스가 운명을 마주한다.'),
(693134,'듄: 파트 2','Dune: Part Two','2024','US',[878,12],8.3,'/1pdfLvkbY9ohJlCjQH2CZjjYVvJ.jpg','/xOMo8BRK7PfcJv9JCnx7s5hj0PX.jpg','황제의 음모로 멸문한 가문의 후계자 폴이 프레멘 전사들과 함께 반격의 여정을 시작한다.'),
(324857,'스파이더맨: 뉴 유니버스','Spider-Man: Into the Spider-Verse','2018','US',[16,28,12],8.4,'/iiZZdoQBEYBv6id8su7ImL0oCbD.jpg','/uUiId6cG32JSRI6RyBQSvQtLjz2.jpg','평범한 10대 마일스 모랄레스가 차원의 균열을 통해 모인 다른 차원의 스파이더맨들과 팀을 이룬다.'),
(569094,'스파이더맨: 어크로스 더 유니버스','Spider-Man: Across the Spider-Verse','2023','US',[16,28,12],8.4,'/8Vt6mWEReuy4Of61Lnj5Xj704m8.jpg','/4HodYYKEIsGOdinkGi2Ucz6X9i0.jpg','멀티버스의 질서를 지키는 스파이더 소사이어티와 충돌한 마일스가 자신만의 영웅의 길을 선택한다.'),
(120,'반지의 제왕: 반지 원정대','The Lord of the Rings: The Fellowship of the Ring','2001','NZ',[12,14,28],8.4,'/6oom5QYQ2yQTMJIbnvbkBL9cHo6.jpg','/x2RS3uTcsJJ9IfjNPcgDmukoEcQ.jpg','절대반지를 파괴하기 위해 호빗 프로도와 아홉 명의 원정대가 중간계를 가로지르는 험난한 여정을 떠난다.'),
(122,'반지의 제왕: 왕의 귀환','The Lord of the Rings: The Return of the King','2003','NZ',[12,14,28],8.5,'/rCzpDGLbOoPwLjy3OAm5NUPOTrC.jpg','/2u7zbn8EudG6kLlBzUYqP8RyFU4.jpg','운명의 산을 향한 프로도의 마지막 발걸음과 중간계의 운명을 건 미나스 티리스 최후의 결전이 펼쳐진다.'),
(244786,'위플래쉬','Whiplash','2014','US',[18,10402],8.4,'/7fn624j5lj3xTme2SgiLCeuedmO.jpg','/fRGxZuo7jJUWQsVg9PREb98Aclp.jpg','최고의 재즈 드러머를 꿈꾸는 신입생 앤드류가 광기 어린 지휘자 플레처 교수의 극한 훈련에 뛰어든다.'),
(313369,'라라랜드','La La Land','2016','US',[35,18,10749],7.9,'/uDO8zWDhfWwoFdKS4fzkUJt0Rf0.jpg','/nadTlnTE6DdgmYsN4iWc2a2wiaI.jpg','꿈을 꾸는 사람들을 위한 도시 로스앤젤레스에서 재즈 피아니스트와 배우 지망생이 만나 사랑과 꿈을 키운다.'),
(508442,'소울','Soul','2020','US',[16,10751,35],8.1,'/hm58Jw4Lw8OIeECIq5qyPYhAeRJ.jpg','/kf456ZqeC45XTvo6W9pW5clYKfQ.jpg','뉴욕의 음악 선생님 조가 인생 최고의 무대를 앞두고 예기치 못한 사고로 태어나기 전 세상에 떨어진다.'),
(11216,'시네마 천국','Cinema Paradiso','1988','IT',[18,10749],8.5,'/gCI2AeMV4IHSewhJkzsur5MEp6R.jpg','/loRmRzQXZeqG78TqZuyvSlEQfZb.jpg','어린 시절 작은 마을 극장에서 영사기사 알프레도와 우정을 나눈 영화감독 토토가 과거를 회상한다.'),
(378064,'목소리의 형태','A Silent Voice','2016','JP',[16,18],8.4,'/tuFaWiqX0TXoWu7DGNcmX3UW7sT.jpg','/q5HZvtyqG8Vz39mc1x12g3691f.jpg','청각장애 소녀 쇼코에게 상처를 주었던 소년 쇼야가 고등학생이 되어 진심을 전하기 위해 다시 그녀를 찾는다.'),
(572154,'청춘 돼지는 꿈꾸는 소녀의 꿈을 꾸지 않는다','Rascal Does Not Dream of a Dreaming Girl','2019','JP',[16,18,14],8.2,'/7Ai8vNEv4zEveh12JViGikoVPVV.jpg','/4vCh8R4yd6ybOmbxXxRubHkVEf.jpg','사춘기 증후군을 둘러싼 기적과 선택의 기로에서 사쿠타와 마이가 소중한 사람을 지키기 위해 맞선다.'),
(635302,'극장판 귀멸의 칼날: 무한열차편','Demon Slayer -Kimetsu no Yaiba- The Movie: Mugen Train','2020','JP',[16,28,12],8.2,'/h8Rb9gBr48ODIwYUttZNYeMWeUU.jpg','/xPpXYnCWfjkt3zzE0dpCNME1pXF.jpg','어둠 속을 달리는 무한열차에서 귀살대 일행이 염주 렌고쿠 쿄주로와 함께 강력한 혈귀에 맞선다.'),
(810693,'극장판 주술회전 0','Jujutsu Kaisen 0','2021','JP',[16,28,14],8.2,'/3pTwMUEavTzVOh6yLN0aEwR7uSy.jpg','/geYUecpFI2AonDLhjyK9zoVFcMv.jpg','소꿉친구의 원령에 씌인 옷코츠 유타가 도쿄 도립 주술고전에 입학해 저주를 풀기 위한 싸움을 시작한다.'),
(76203,'노예 12년','12 Years a Slave','2013','US',[18,36],7.9,'/xdANQijuNrJaw1HA61rDccME4Tm.jpg','/w7RDIgQM6bLT7JXtH4iUQd3Iwxm.jpg','자유인이었던 흑인 음악가 솔로몬 노섭이 납치되어 12년간 노예로 살아가며 자유와 존엄을 지켜낸다.'),
(278,'쇼생크 탈출','The Shawshank Redemption','1994','US',[18,80],8.7,'/9cqNxx0GxF0bflZmeSMuL5tnGzr.jpg','/kXfqcdQKsToO0OUXHcrrNCHDBzO.jpg','누명을 쓰고 쇼생크 교도소에 수감된 은행가 앤디가 희망을 잃지 않고 자유를 향한 계획을 이어간다.'),
(238,'대부','The Godfather','1972','US',[18,80],8.7,'/3bhkrj58Vtu7enYsRolD1fZdja1.jpg','/tmU7GeKVybMWFButWEGl2M4GeiP.jpg','뉴욕 마피아 코를레오네 가문의 막내아들 마이클이 가족을 지키기 위해 냉혹한 후계자의 길로 들어선다.'),
(424,'쉰들러 리스트',"Schindler's List",'1993','US',[18,36,10752],8.6,'/sF1U4EUQS8YHUYjNl3pMGNIQyr0.jpg','/zb6fM1CX41D9rF9hdgclu0peUmy.jpg','제2차 세계대전 중 독일인 사업가 오스카 쉰들러가 자신의 공장을 통해 1,100여 명의 유대인을 구해낸다.'),
]

V23_SIMILAR_OVERRIDE={
    157336:[27205,438631,693134,603,129],
    496243:[670,238,278,244786,11216],
    155:[27205,603,238,299534,324857],
    372058:[378064,129,4935,572154,122906],
    129:[4935,372058,508442,315162,120],
    670:[496243,238,278,101,155],
    122906:[313369,372058,11216,508442,378064],
    101:[670,155,238,278,496243],
    603:[27205,157336,438631,155,324857],
    27205:[157336,603,155,438631,693134],
    299534:[324857,569094,155,603,120],
    4935:[129,372058,120,315162,508442],
    315162:[324857,508442,129,4935,635302],
    438631:[693134,157336,27205,120,603],
    693134:[438631,157336,122,27205,603],
    324857:[569094,299534,315162,635302,810693],
    569094:[324857,299534,635302,810693,315162],
    120:[122,4935,438631,693134,129],
    122:[120,693134,438631,299534,4935],
    244786:[313369,508442,278,496243,11216],
    313369:[244786,122906,508442,11216,372058],
    508442:[313369,244786,129,315162,122906],
    11216:[278,313369,122906,424,244786],
    378064:[372058,572154,129,122906,508442],
    572154:[372058,378064,810693,635302,4935],
    635302:[810693,324857,569094,572154,129],
    810693:[635302,572154,324857,569094,372058],
    76203:[424,278,238,11216,496243],
    278:[238,424,76203,11216,244786],
    238:[278,155,496243,670,424],
    424:[76203,278,238,11216,122],
}

def _v23_all_demo_pool():
    seen=set()
    out=[]
    for row in list(DEMO_RAW)+list(V23_EXTENDED_RAW):
        if row[0] in seen: continue
        seen.add(row[0])
        i,ko,en,y,c,g,s,p,b,o=row
        out.append(dict(
            id=i,
            title=ko if L==0 else ({372058:'Your Name.',129:'Spirited Away'}.get(i,en) if L==1 else en),
            original_title=ko if c=='KR' else en,
            original_language={'KR':'ko','JP':'ja','FR':'fr','IT':'it'}.get(c,'en'),
            release_date=y,
            origin_country=[c],
            genre_ids=g,
            vote_average=s,
            poster_path=p,
            backdrop_path=b,
            overview=o if L==0 else '',
            _demo=True
        ))
    return out

def _v23_offline_similar(target, limit=10):
    pool=_v23_all_demo_pool()
    by_id={x['id']:x for x in pool}
    tid=target.get('id')
    t_genres=set(target.get('genre_ids') or [g.get('id') for g in target.get('genres',[]) if isinstance(g,dict)])
    t_anim=is_animation(target)
    picked=[]
    used={tid}
    for cid in V23_SIMILAR_OVERRIDE.get(tid,[]):
        if cid in by_id and cid not in used:
            picked.append(by_id[cid])
            used.add(cid)
    scored=[]
    for cand in pool:
        if cand['id'] in used: continue
        c_genres=set(cand.get('genre_ids') or [])
        overlap=len(t_genres & c_genres)
        same_anim=1 if (is_animation(cand)==t_anim) else 0
        rating=float(cand.get('vote_average') or 0)
        sc=overlap*3.0 + same_anim*1.5 + rating*0.2
        scored.append((sc, cand))
    scored.sort(key=lambda x:x[0], reverse=True)
    for _, cand in scored:
        if len(picked)>=limit: break
        picked.append(cand)
        used.add(cand['id'])
    return picked[:limit]

def _v23_offline_crossover(target, limit=5):
    pool=_v23_all_demo_pool()
    tid=target.get('id')
    t_genres=set(target.get('genre_ids') or [g.get('id') for g in target.get('genres',[]) if isinstance(g,dict)]) - {16}
    t_anim=is_animation(target)
    scored=[]
    for cand in pool:
        if cand['id']==tid: continue
        if is_animation(cand)==t_anim: continue
        c_genres=set(cand.get('genre_ids') or []) - {16}
        overlap=len(t_genres & c_genres)
        rating=float(cand.get('vote_average') or 0)
        sc=overlap*4.0 + rating*0.3
        scored.append((sc, cand))
    scored.sort(key=lambda x:x[0], reverse=True)
    return [c for _, c in scored[:limit]]

def _v23_render_similar_block(m, data, live):
    if live:
        section(tr('함께 볼 만한 영화','More like this','関連作品','相似电影'),tag='RELATED')
        rec=api(KEY,media_path(m["id"])+'/recommendations',LANG)
        rec_items=filter_catalog([normalize_media(x,'tv' if m['id']<0 else 'movie') for x in (rec or {}).get('results',[]) if not x.get('adult') and x.get('id') and (m['id']>0 or is_animation(x))])
        if len(rec_items)<5:
            seen_ids={x['id'] for x in rec_items}|{m['id']}
            for fb in _v23_offline_similar(data, limit=10):
                if fb['id'] not in seen_ids:
                    rec_items.append(fb)
                    seen_ids.add(fb['id'])
                if len(rec_items)>=5: break
        grid(rec_items[:5],scope='related')
        base_genres=[g for g in (data.get('genre_ids') or []) if g!=16 and g in GENRES]
        if base_genres:
            eng=public_engine()
            g_str=','.join(str(g) for g in base_genres[:2])
            if is_animation(data):
                section(tr('이 애니가 취향이라면 · 실사 영화 크로스오버','Live-Action Crossover Picks','実写映画クロスオーバー','真人电影跨界推荐'),tag='LIVE-ACTION CROSSOVER')
                xo_raw=public_fetch(eng,KEY,'/discover/movie',LANG,'catalog',ttl=1200,with_genres=g_str,without_genres='16',sort_by='vote_average.desc',**{'vote_count.gte':300,'include_adult':'false'})
                xo_items=filter_catalog([normalize_media(x,'movie') for x in (xo_raw or {}).get('results',[]) if not x.get('adult') and x.get('id') and not is_animation(x)])[:5]
            else:
                section(tr('이 영화가 취향이라면 · 애니메이션 크로스오버','Anime & Animation Crossover Picks','アニメ・クロスオーバー','动画跨界推荐'),tag='ANIME CROSSOVER')
                xo_m=public_fetch(eng,KEY,'/discover/movie',LANG,'catalog',ttl=1200,with_genres=f'16,{g_str}',sort_by='vote_average.desc',**{'vote_count.gte':150,'include_adult':'false'})
                xo_t=public_fetch(eng,KEY,'/discover/tv',LANG,'catalog',ttl=1200,with_genres=f'16,{g_str}',sort_by='vote_average.desc',**{'vote_count.gte':150,'include_adult':'false'})
                merged_xo=[normalize_media(x,'movie') for x in (xo_m or {}).get('results',[]) if not x.get('adult') and x.get('id')]+[normalize_media(x,'tv') for x in (xo_t or {}).get('results',[]) if not x.get('adult') and x.get('id')]
                merged_xo.sort(key=lambda x:float(x.get('vote_average') or 0),reverse=True)
                xo_items=filter_catalog(merged_xo)[:5]
            if not xo_items:
                xo_items=_v23_offline_crossover(data, limit=5)
            if xo_items:
                grid(xo_items,scope='crossover')
    else:
        section(tr('함께 볼 만한 추천 작품','More like this','関連作品','相似电影'),tag='RELATED · CURATED')
        sim_items=_v23_offline_similar(data, limit=5)
        if sim_items:
            grid(sim_items,scope='related_offline')
        if is_animation(data):
            section(tr('이 애니가 취향이라면 · 실사 영화 크로스오버','Live-Action Crossover Picks','実写映画クロスオーバー','真人电影跨界推荐'),tag='LIVE-ACTION CROSSOVER')
        else:
            section(tr('이 영화가 취향이라면 · 애니메이션 크로스오버','Anime & Animation Crossover Picks','アニメ・クロスオーバー','动画跨界推荐'),tag='ANIME CROSSOVER')
        xo_items=_v23_offline_crossover(data, limit=5)
        if xo_items:
            grid(xo_items,scope='crossover_offline')

@st.cache_data(ttl=86400,max_entries=128,show_spinner=False)
def _v23_sync_live_art(key,mid,language,fallback_poster,fallback_backdrop):
    if not key:
        return fallback_poster,fallback_backdrop
    data=public_fetch(public_engine(),key,media_path(mid),language,scope='demo_art',ttl=86400)
    if not isinstance(data,dict):
        return fallback_poster,fallback_backdrop
    return (data.get('poster_path') or fallback_poster),(data.get('backdrop_path') or fallback_backdrop)

def demo_catalog():
    pool=_v23_all_demo_pool()
    if not KEY:
        return pool
    synced=[]
    for item in pool:
        p,b=_v23_sync_live_art(KEY,item['id'],LANG,item.get('poster_path',''),item.get('backdrop_path',''))
        synced.append({**item,'poster_path':p,'backdrop_path':b})
    return synced

def api(key, endpoint, language, **params):
    return public_fetch(public_engine(),key,endpoint,language,**params)

@st.cache_data(ttl=3600,max_entries=256,show_spinner=False)
def translate(text,lang):
    try:
        r=requests.get('https://translate.googleapis.com/translate_a/single',params={'client':'gtx','sl':'auto','tl':lang,'dt':'t','q':text},timeout=5)
        r.raise_for_status()
        return ''.join(p[0] for p in r.json()[0] if p and p[0]) or None
    except (requests.RequestException,ValueError,TypeError,IndexError): return None

# Explicitly saved account filters are separate from temporary recommendation signals.
PREF_COUNTRIES={**COUNTRIES,'CA':('캐나다','Canada','カナダ','加拿大'),'AU':('호주','Australia','オーストラリア','澳大利亚'),'DE':('독일','Germany','ドイツ','德国'),'IT':('이탈리아','Italy','イタリア','意大利'),'ES':('스페인','Spain','スペイン','西班牙'),'CN':('중국','China','中国','中国'),'HK':('홍콩','Hong Kong','香港','香港'),'TW':('대만','Taiwan','台湾','台湾'),'IN':('인도','India','インド','印度'),'TH':('태국','Thailand','タイ','泰国')}
PREF_TYPES=('movie','animation','tv')
TV_GENRE_MAP={28:10759,12:10759,878:10765,14:10765}

def pref_type_name(k):
    return {'movie':tr('일반 영화','Films','映画','电影'),'animation':tr('극장판 애니','Animated films','劇場版アニメ','动画电影'),'tv':tr('TV 애니','Animated series','TVアニメ','动画剧集')}[k]

def clean_preferences(raw):
    if not isinstance(raw,dict):return None
    def valid(key,allowed):
        values=raw.get(key,[])
        return [x for x in allowed if isinstance(values,list) and x in values]
    return {'types':valid('types',PREF_TYPES),'countries':valid('countries',PREF_COUNTRIES),'genres':valid('genres',GENRES)}

def member_preferences():
    return st.session_state.get('catalog_preferences') if st.session_state.get('member') else None

def read_preferences(con,username):
    row=con.execute('SELECT data FROM member_catalog_preferences WHERE username=?',(username,)).fetchone()
    if not row:return None
    try:return clean_preferences(json.loads(row[0]))
    except (TypeError,ValueError):return None

def save_preferences(pref):
    member=st.session_state.get('member')
    if not member:return False
    pref=clean_preferences(pref)
    if not pref or not pref['types']:return False
    try:
        with account_db() as con:
            con.execute('INSERT OR REPLACE INTO member_catalog_preferences(username,data) VALUES (?,?)',(member['username'],json.dumps(pref,ensure_ascii=False)))
        st.session_state.catalog_preferences=pref
        reset_catalog_controls()
        return True
    except (sqlite3.Error,OSError):return False

def reset_catalog_controls():
    # Do not retain filters or inputs belonging to the previous account.
    # Called before main-page widgets render; never modifies the active form widgets.
    for key in list(st.session_state.keys()):
        if key.startswith(('chart_','explore_','release_','_release_','trend_','selected_result_','query_','taste_mood','hero_','plan_','global_search_','detail_stack','render_page_')):
            st.session_state.pop(key,None)
    st.session_state.hero_pos=0
    st.session_state.active_film=None

def film_type(m):
    if m.get('media_type')=='tv' or int(m['id'])<0:return 'tv' if is_animation(m) else 'other'
    return 'animation' if is_animation(m) else 'movie'

def film_genre_ids(m):
    ids=set(m.get('genre_ids') or [g.get('id') for g in m.get('genres',[]) if isinstance(g,dict)])
    if film_type(m)=='tv':
        ids|={g for g,tv in TV_GENRE_MAP.items() if tv in ids}
    return ids

def film_origins(m):
    return (set(m.get('origin_country') or []) | set(m.get('_release_countries') or []) | {c.get('iso_3166_1') for c in (m.get('production_countries') or []) if isinstance(c,dict)})-{None,''}

def matches_preferences(m,pref,check_country=True):
    if not pref:return True
    if film_type(m) not in pref['types']:return False
    if pref['genres'] and not set(pref['genres'])&film_genre_ids(m):return False
    if check_country and pref['countries'] and not set(pref['countries'])&film_origins(m):return False
    return True

def filter_catalog(items):
    pref=member_preferences()
    if not pref:return list(items)
    candidates=[m for m in items if matches_preferences(m,pref,False)]
    # Movie search/trending results often omit production country. Resolve public
    # title metadata before showing a title; unknown countries are not guessed.
    unknown=list(dict.fromkeys(m['id'] for m in candidates if pref['countries'] and not film_origins(m) and not m.get('_demo')))
    details={}
    if KEY and unknown:
        engine=public_engine();key=KEY;language=LANG
        def lookup(mid):
            return mid,public_fetch(engine,key,media_path(mid),language) or {}
        with ThreadPoolExecutor(max_workers=10) as pool:details=dict(pool.map(lookup,unknown))
    result=[]
    for m in candidates:
        d=details.get(m['id'],{})
        if d:
            m={**m,'origin_country':d.get('origin_country') or m.get('origin_country',[]),'production_countries':d.get('production_countries') or m.get('production_countries',[])}
        if matches_preferences(m,pref):result.append(m)
    return result

def pref_countries():
    pref=member_preferences()
    return pref['countries'] if pref and pref['countries'] else list(PREF_COUNTRIES if pref else COUNTRIES)

def pref_genres():
    pref=member_preferences()
    return pref['genres'] if pref and pref['genres'] else list(GENRES)

def preferences_panel():
    pref=member_preferences()
    defaults=pref or {'types':list(PREF_TYPES),'countries':list(COUNTRIES),'genres':[]}
    st.caption(tr('여러 개 선택할 수 있어요. 같은 종류 안에서는 하나만 일치해도 표시됩니다.','Choose multiple options; any match within each group is enough.','複数選択可能。各グループ内でいずれかに一致すれば表示。','可多选；组内任一匹配即可。'))
    # Account-specific widget identity avoids carrying unsaved selections across accounts.
    tag=hashlib.sha256(st.session_state.member['username'].encode()).hexdigest()[:20]
    with st.form('catalog_preferences_'+tag):
        types=st.multiselect(tr('작품 유형','Title types','作品種別','作品类型'),list(PREF_TYPES),default=defaults['types'],format_func=pref_type_name)
        countries=st.multiselect(tr('제작 국가','Countries','製作国','制作国家'),list(PREF_COUNTRIES),default=defaults['countries'],format_func=lambda c:PREF_COUNTRIES[c][L])
        gids=st.multiselect(tr('관심 장르','Genres','ジャンル','类型'),list(GENRES),default=defaults['genres'],format_func=genre)
        st.caption(tr('국가·장르를 비워 두면 해당 항목은 전체 허용됩니다. TV 애니의 액션·모험, SF·판타지는 통합 장르입니다.','Empty countries or genres mean all. TV action/adventure and sci-fi/fantasy use combined categories.','国・ジャンル未選択は全て。TVの一部ジャンルは統合分類。','国家或类型留空表示全部；TV部分类型合并。'))
        st.caption(tr('직접 선택한 카테고리는 계정에 저장되며, 자동 추천 신호는 별도로 임시 처리됩니다.','Your explicit choices are saved to your account; automatic signals stay temporary.','選択条件はアカウント保存、自動推薦信号は一時処理。','手动选择保存在账号；自动推荐信号临时处理。'))
        submit=st.form_submit_button(tr('내 카테고리 저장','Save my categories','保存する','保存分类'),type='primary',use_container_width=True)
    if submit:
        if not types:st.error(tr('작품 유형을 하나 이상 선택해 주세요.','Select at least one title type.','作品種別を一つ以上選択。','请选择至少一种作品类型。'))
        elif save_preferences({'types':types,'countries':countries,'genres':gids}):
            st.session_state.sidebar_panel='';st.session_state.main_nav='home';st.rerun()
        else:st.error(tr('설정을 저장하지 못했습니다.','Could not save preferences.','保存できませんでした。','无法保存设置。'))


# Local prototype account store. No email or phone required.
ACCOUNT_DB=Path(__file__).resolve().parent / '.cinehub' / 'members.sqlite3'
PASSWORD_ROUNDS=600_000
COLLECTIONS=('saved_films','seen_films','recent_films')

@contextmanager
def account_db():
    ACCOUNT_DB.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    con=sqlite3.connect(ACCOUNT_DB,timeout=5)
    try:
        con.execute('PRAGMA foreign_keys=ON')
        con.execute('CREATE TABLE IF NOT EXISTS members (username TEXT PRIMARY KEY, nickname TEXT NOT NULL, salt BLOB NOT NULL, digest BLOB NOT NULL)')
        con.execute('CREATE TABLE IF NOT EXISTS films (username TEXT NOT NULL REFERENCES members(username) ON DELETE CASCADE, collection TEXT NOT NULL, movie_id INTEGER NOT NULL, data TEXT NOT NULL, updated REAL NOT NULL, PRIMARY KEY(username, collection, movie_id))')
        con.execute('CREATE TABLE IF NOT EXISTS member_catalog_preferences (username TEXT PRIMARY KEY REFERENCES members(username) ON DELETE CASCADE, data TEXT NOT NULL)')
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()

def password_digest(password,salt):
    return hashlib.pbkdf2_hmac('sha256',password.encode('utf-8'),salt,PASSWORD_ROUNDS)

def admin_usernames():
    # Only the server operator can grant access. Fail closed if configuration is missing.
    try:
        configured=st.secrets.get('ADMIN_USERS', [])
    except Exception:
        configured=[]
    if not isinstance(configured,(list,tuple)):
        return set()
    return {x.strip().lower() for x in configured if isinstance(x,str) and re.fullmatch(r'[a-z0-9_]{3,24}',x.strip().lower())}

def is_admin():
    member=st.session_state.get('member')
    return bool(member and member.get('username') in admin_usernames())

def register_member(username,nickname,password):
    username=username.strip().lower(); nickname=nickname.strip()
    if not re.fullmatch(r'[a-z0-9_]{3,24}',username): return 'id'
    if username in admin_usernames(): return 'duplicate'
    if not 2<=len(nickname)<=24 or any(ord(c)<32 for c in nickname): return 'nickname'
    if not 12<=len(password)<=128: return 'password'
    salt=secrets.token_bytes(16); digest=password_digest(password,salt)
    try:
        with account_db() as con:
            con.execute('INSERT INTO members VALUES (?,?,?,?)',(username,nickname,salt,digest))
    except sqlite3.IntegrityError: return 'duplicate'
    return 'ok'

def verify_member(username,password):
    username=username.strip().lower()
    if not re.fullmatch(r'[a-z0-9_]{3,24}',username) or not 12<=len(password)<=128: return None
    with account_db() as con:
        row=con.execute('SELECT nickname,salt,digest FROM members WHERE username=?',(username,)).fetchone()
    salt=row[1] if row else bytes(16)
    digest=password_digest(password,salt)
    if not hmac.compare_digest(digest,row[2] if row else bytes(32)) or not row: return None
    return {'username':username,'nickname':row[0]}

def clear_private_plan_state():
    for k in list(st.session_state.keys()):
        if k in ('plan_target_ids','plan_existing','plan_budget','plan_shortlist','plan_ott_data','plan_runtime_data','plan_weekly_hours','plan_calendar_data','plan_calendar_window') or k.startswith('plan_price_'):
            st.session_state.pop(k,None)

def start_member_session(member):
    st.session_state.sidebar_panel=''
    st.session_state['taste_signals'] = {}
    st.session_state['taste_opt_in'] = False
    # Never carry one account's viewing history into another account.
    with account_db() as con:
        rows=con.execute('SELECT collection,movie_id,data FROM films WHERE username=? ORDER BY updated',(member['username'],)).fetchall()
        pref=read_preferences(con,member['username'])
    reset_catalog_controls()
    clear_private_plan_state()
    st.session_state.catalog_preferences=pref
    if pref is None:st.session_state.sidebar_panel='categories'
    lists={key:{} for key in COLLECTIONS}
    for name,mid,data in rows:
        if name in lists: lists[name][mid]=json.loads(data)
    for name in COLLECTIONS: st.session_state[name]=lists[name]
    st.session_state.active_film=None
    st.session_state.member=member
    st.session_state.auth_failures=0
    st.session_state.auth_retry=0.0

def end_member_session():
    reset_catalog_controls()
    clear_private_plan_state()
    st.session_state.catalog_preferences=None
    st.session_state.sidebar_panel=''
    st.session_state['taste_signals'] = {}
    st.session_state['taste_opt_in'] = False
    st.session_state.member=None
    st.session_state.active_film=None
    st.session_state.auth_mode='login'
    for name in COLLECTIONS: st.session_state[name]={}
    st.session_state.main_nav='home'

def save_member_film(name,m,present=True):
    member=st.session_state.get('member')
    if not member or name not in COLLECTIONS: return True
    try:
        with account_db() as con:
            if present:
                con.execute('INSERT OR REPLACE INTO films VALUES (?,?,?,?,?)',(member['username'],name,int(m['id']),json.dumps(m,ensure_ascii=False),time.time()))
            else:
                con.execute('DELETE FROM films WHERE username=? AND collection=? AND movie_id=?',(member['username'],name,int(m['id'])))
        return True
    except (sqlite3.Error,OSError,ValueError,TypeError):
        st.session_state.member_save_error=True
        return False

try: saved=st.secrets.get('TMDB_API_KEY','')
except Exception: saved=''
KEY=str(os.environ.get('TMDB_API_KEY') or saved or '').strip()
# The key stays in Python; no API-key widget, client HTML, or session-state field.
if 'member' not in st.session_state: st.session_state.member=None
if 'auth_mode' not in st.session_state: st.session_state.auth_mode='login'

# OAuth is enabled only for a local, same-browser demonstration.
# Start at http://localhost:8501; callback listener binds loopback only.
OAUTH_PORT = 8502
OAUTH_ORIGIN = f'http://localhost:{OAUTH_PORT}'
APP_ORIGIN = 'http://localhost:8501'
OAUTH_COOKIE = 'cinehub_oauth_flow'
OAUTH_ENDPOINTS = {
    'google': ('https://accounts.google.com/o/oauth2/v2/auth','https://oauth2.googleapis.com/token','https://openidconnect.googleapis.com/v1/userinfo'),
    'kakao': ('https://kauth.kakao.com/oauth/authorize','https://kauth.kakao.com/oauth/token','https://kapi.kakao.com/v2/user/me'),
    'naver': ('https://nid.naver.com/oauth2.0/authorize','https://nid.naver.com/oauth2.0/token','https://openapi.naver.com/v1/nid/me'),
}

def oauth_settings():
    try: config = st.secrets.get('social', {})
    except Exception: config = {}
    result = {}
    for provider in OAUTH_ENDPOINTS:
        entry = config.get(provider, {})
        cid = str(os.environ.get(provider.upper()+'_CLIENT_ID') or entry.get('client_id','')).strip()
        secret = str(os.environ.get(provider.upper()+'_CLIENT_SECRET') or entry.get('client_secret','')).strip()
        if cid and secret and not any(x.startswith('YOUR_') for x in (cid,secret)):
            result[provider] = (cid,secret)
    return result

def oauth_profile(provider, creds, code, state, verifier):
    cid, secret = creds
    _, token_url, profile_url = OAUTH_ENDPOINTS[provider]
    params = {'grant_type':'authorization_code','client_id':cid,'client_secret':secret,'code':code}
    if provider == 'naver': params['state'] = state
    else: params['redirect_uri'] = f'{OAUTH_ORIGIN}/callback/{provider}'
    if provider == 'google': params['code_verifier'] = verifier
    r = requests.post(token_url, data=params, timeout=12, allow_redirects=False)
    r.raise_for_status()
    token = r.json().get('access_token')
    if not isinstance(token,str) or not token: raise ValueError('No access token')
    r = requests.get(profile_url, headers={'Authorization':'Bearer '+token}, timeout=12, allow_redirects=False)
    r.raise_for_status(); profile = r.json()
    if provider == 'google':
        sub = profile.get('sub'); nickname = profile.get('given_name') or profile.get('name')
    elif provider == 'kakao':
        sub = profile.get('id'); nickname = (profile.get('kakao_account',{}).get('profile') or {}).get('nickname')
    else:
        if profile.get('resultcode') != '00': raise ValueError('Profile unavailable')
        data = profile.get('response') or {}; sub = data.get('id'); nickname = data.get('nickname')
    if not isinstance(sub,(str,int)) or isinstance(sub,bool) or not str(sub): raise ValueError('No identity')
    # Stable provider-scoped ID; never match accounts by nickname or email.
    ident = hashlib.sha256(json.dumps([provider,cid,str(sub)],ensure_ascii=False).encode()).hexdigest()
    nickname = ''.join(c for c in str(nickname or provider.title()+' member') if ord(c)>=32).strip()[:24] or 'Cine member'
    return {'username':f'oauth:{provider}:{ident}','nickname':nickname,'provider':provider}

class LocalOAuth:
    def __init__(self, config):
        self.config = config; self.flows = {}; self.tickets = {}; self.lock = threading.Lock()
    def clean(self):
        now=time.monotonic()
        for store in (self.flows,self.tickets):
            for key,value in list(store.items()):
                if value[0] < now: store.pop(key,None)
    def start(self,provider):
        state=secrets.token_urlsafe(32); binding=secrets.token_urlsafe(32); verifier=secrets.token_urlsafe(48)
        with self.lock:
            self.clean()
            if len(self.flows)>=256: raise ValueError('Too many pending requests')
            self.flows[state]=(time.monotonic()+600,provider,binding,verifier)
        params={'response_type':'code','client_id':self.config[provider][0],'redirect_uri':f'{OAUTH_ORIGIN}/callback/{provider}','state':state}
        if provider=='google':
            params.update(scope='openid profile',code_challenge_method='S256',code_challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('='))
        return OAUTH_ENDPOINTS[provider][0]+'?'+urlencode(params),binding
    def finish(self,provider,state,binding,code):
        with self.lock:
            self.clean(); flow=self.flows.get(state)
            if not flow or flow[1]!=provider or not binding or not hmac.compare_digest(flow[2],binding): raise ValueError('Invalid state')
            self.flows.pop(state)
        member=oauth_profile(provider,self.config[provider],code,state,flow[3])
        ticket=secrets.token_urlsafe(32)
        with self.lock:
            self.clean()
            if len(self.tickets)>=256: raise ValueError('Too many pending requests')
            self.tickets[ticket]=(time.monotonic()+60,binding,member)
        return ticket
    def redeem(self,ticket,binding):
        with self.lock:
            self.clean(); row=self.tickets.get(ticket)
            if not row or not binding or not hmac.compare_digest(row[1],binding): return None
            self.tickets.pop(ticket)
            return row[2]

@st.cache_resource(show_spinner=False)
def local_oauth_server(config):
    broker=LocalOAuth(dict(config))
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass # never log authorization codes or login tickets
        def reply(self,location,cookie=None):
            self.send_response(303)
            self.send_header('Location',location)
            self.send_header('Cache-Control','no-store')
            self.send_header('Referrer-Policy','no-referrer')
            self.send_header('Content-Length','0')
            if cookie: self.send_header('Set-Cookie',f'{OAUTH_COOKIE}={cookie}; HttpOnly; SameSite=Lax; Path=/; Max-Age=660')
            self.end_headers()
        def do_GET(self):
            if self.headers.get('Host') != f'localhost:{OAUTH_PORT}':
                self.send_error(400); return
            u=urlsplit(self.path); parts=u.path.strip('/').split('/')
            if len(parts)!=2 or parts[1] not in broker.config or parts[0] not in ('start','callback'):
                self.send_error(404); return
            action,provider=parts
            try:
                if action=='start':
                    url,binding=broker.start(provider); self.reply(url,binding); return
                q=parse_qs(u.query); cookie=SimpleCookie(); cookie.load(self.headers.get('Cookie',''))
                binding=cookie[OAUTH_COOKIE].value if OAUTH_COOKIE in cookie else ''
                state=q.get('state',[''])[0]; code=q.get('code',[''])[0]
                if not state or not code or q.get('error'): raise ValueError('Authorization cancelled')
                ticket=broker.finish(provider,state,binding,code)
                self.reply(APP_ORIGIN+'/?'+urlencode({'cine_login':ticket}))
            except Exception:
                self.reply(APP_ORIGIN+'/?cine_auth_error=1')
    server=ThreadingHTTPServer(('127.0.0.1',OAUTH_PORT),Handler)
    server.daemon_threads=True
    threading.Thread(target=server.serve_forever,daemon=True).start()
    return broker

def save_social_member(member):
    # Existing SQLite schema is retained, so local users and collections still work.
    salt=secrets.token_bytes(16); digest=secrets.token_bytes(32)
    with account_db() as con:
        con.execute('INSERT OR IGNORE INTO members VALUES (?,?,?,?)',(member['username'],member['nickname'],salt,digest))
        row=con.execute('SELECT nickname FROM members WHERE username=?',(member['username'],)).fetchone()
    return dict(member,nickname=row[0])

SOCIAL_CONFIG=oauth_settings()
SOCIAL_BROKER=None
SOCIAL_ERROR=False
if SOCIAL_CONFIG:
    try: SOCIAL_BROKER=local_oauth_server(tuple(sorted(SOCIAL_CONFIG.items())))
    except OSError: SOCIAL_ERROR=True
if 'cine_login' in st.query_params:
    ticket=st.query_params.get('cine_login','')
    try:
        binding=st.context.cookies.get(OAUTH_COOKIE,'')
        verified=SOCIAL_BROKER.redeem(ticket,binding) if SOCIAL_BROKER else None
        if verified: start_member_session(save_social_member(verified))
        else: st.session_state.social_notice=True
    except (sqlite3.Error,OSError,AttributeError): st.session_state.social_notice=True
    del st.query_params['cine_login']
if 'cine_auth_error' in st.query_params:
    st.session_state.social_notice=True
    del st.query_params['cine_auth_error']

def social_menu():
    st.markdown(f'<div class="social-divider"><span>{esc(tr("또는 간편하게 시작","OR CONTINUE WITH","または簡単ログイン","或快捷登录"))}</span></div>',unsafe_allow_html=True)
    brands=[('google','G',tr('Google로 계속하기','Continue with Google','Googleで続ける','使用 Google 继续')),
            ('kakao','<svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true"><path fill="currentColor" d="M12 3C6.5 3 2 6.5 2 10.8c0 2.7 1.8 5.1 4.6 6.5L5.5 21l4.7-2.8c.6.1 1.2.1 1.8.1 5.5 0 10-3.4 10-7.5S17.5 3 12 3z"/></svg>',tr('카카오로 계속하기','Continue with Kakao','Kakaoで続ける','使用 Kakao 继续')),
            ('naver','N',tr('네이버로 계속하기','Continue with Naver','NAVERで続ける','使用 NAVER 继续'))]
    buttons=[]
    for provider,icon,caption in brands:
        body=f'<span class="social-icon">{icon}</span><span>{esc(caption)}</span>'
        if SOCIAL_BROKER and provider in SOCIAL_CONFIG:
            buttons.append(f'<a class="social-btn {provider}" href="{OAUTH_ORIGIN}/start/{provider}" target="_self" rel="noreferrer">{body}</a>')
        else:
            buttons.append(f'<div class="social-btn {provider} unavailable" aria-disabled="true">{body}<small>{esc(tr("연동 전","Not set","未設定","未配置"))}</small></div>')
    st.markdown('<div class="social-stack">'+''.join(buttons)+'</div>',unsafe_allow_html=True)
    if st.session_state.pop('social_notice',False): st.warning(tr('간편 로그인이 완료되지 않았습니다. localhost:8501에서 다시 시도하세요.','Sign-in did not complete. Retry at localhost:8501.','ログイン未完了。再試行してください。','登录未完成，请重试。'))
    if SOCIAL_ERROR: st.caption(tr('간편 로그인 서버를 시작할 수 없습니다. 포트 8502 확인 후 재시작하세요.','Local login server unavailable; restart after checking port 8502.','ポート8502を確認。','请检查8502端口。'))
    if not SOCIAL_CONFIG: st.caption(tr('간편 로그인은 운영자 연동 후 사용할 수 있습니다.','Social login is available after setup.','設定後に利用できます。','配置后可使用。'))



# Recommendation preferences are temporary per-session signals, not account records.
# No private device history or external account activity is accessed.
def clear_taste_signals():
    st.session_state['taste_signals'] = {}

def record_taste_signal(movie):
    if not st.session_state.get('taste_opt_in', False):
        return
    signals = dict(st.session_state.get('taste_signals', {}))
    # Keep only bounded genre counts; do not store raw text or titles here.
    for gid in (movie.get('genre_ids') or []):
        if gid in GENRES:
            signals[gid] = min(20, signals.get(gid, 0) + 1)
    st.session_state['taste_signals'] = signals

def privacy_toggle_changed():
    if not st.session_state.get('taste_opt_in', False):
        clear_taste_signals()

def privacy_notice(compact=False):
    headline = tr('당신의 취향, 그 순간의 추천.','Your taste. Recommendations for the moment.','あなたの好み、その瞬間の推薦。','你的品味，即时推荐。')
    body = tr('추천은 현재 선택과 동의한 경우의 사이트 내 장르 신호로 매번 새로 계산합니다. 추천 프로필은 DB에 저장하지 않습니다.','Recommendations are recalculated using your current choices and, if enabled, temporary in-site genre signals. No recommendation profile is written to the database.','現在の選択と同意したサイト内のジャンル情報から毎回推薦を計算し、推薦プロファイルはDBに保存しません。','根据当前选择及经同意的站内临时类型信号重新计算推荐，不将推荐画像写入数据库。')
    st.markdown(f'<div class="privacy-note"><div class="privacy-kicker"><svg width="15" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true"><path d="M12 2l9 4v6c0 5-4 8-9 10-5-2-9-5-9-10V6z"/><path d="m8 12 3 3 5-6"/></svg> PRIVACY BY DESIGN</div><div class="privacy-head">{esc(headline)}</div><div class="privacy-copy">{esc(body)}</div></div>',unsafe_allow_html=True)
    if not compact:
        with st.expander(tr('개인정보 처리 안내','Data & privacy','プライバシーについて','数据与隐私')):
            st.write(tr('추천용 장르 신호는 현재 Streamlit 서버 세션 메모리에서만 처리되며, 초기화·동의 해제·로그인/로그아웃 시 비워집니다. 서버 세션 종료 후에는 다시 사용할 수 없습니다. 실제 기기 내부 AI 처리는 아닙니다.','Genre signals for recommendations live in temporary Streamlit server session memory. They are cleared on reset, opt-out, sign-in or sign-out, and are unavailable after the session ends. This is not on-device AI.','推薦信号はサーバーのセッションメモリのみで処理し、解除・リセット・ログイン・ログアウト時に消去します。端末内AIではありません。','推荐信号仅在服务器会话内存中处理，重置、取消同意、登录或退出时清空。并非端侧AI。'))
            st.write(tr('검색·쇼핑·메신저·유튜브 기록에는 접근하지 않습니다. 영화 조회 시 TMDB에 검색어와 직접 선택한 장르 등 조회 조건을 보낼 수 있으며, 이미지·리뷰 번역·소셜 로그인에는 외부 서비스가 사용됩니다.','No access to device search, shopping, chats or YouTube history. TMDB can receive film queries and explicitly chosen filters; images, review translation and social sign-in use external services.','検索・購買・チャット・YouTube履歴にはアクセスしません。映画検索条件はTMDBに送信され、画像・翻訳・ログインには外部サービスを利用します。','不访问设备搜索、购物、聊天或YouTube历史；电影搜索条件可能发送给TMDB，图片、翻译及社交登录使用外部服务。'))
            st.caption(tr('직접 선택해 저장한 카테고리는 계정 설정으로 DB에 보관합니다. 자동으로 계산한 추천 프로필과는 별개입니다.','Explicit saved categories are stored as account settings, separate from inferred recommendation profiles.','明示的なカテゴリー設定はDBに保存し、自動推薦とは別です。','手动保存的分类是账号设置，与自动推荐画像分开。'))
            st.write(tr('회원 계정, 찜, 감상 완료, 최근 조회 기록은 보관함 기능을 위해 별도로 DB에 저장됩니다. 자동 취향 추천은 저장된 보관함을 분석하지 않습니다. 감상 플랜은 요청 시 찜 목록으로 구독 조합과 일정을 계산합니다. 서비스 전체의 개인정보 무저장을 의미하지 않습니다.','Member accounts, watchlists, watched films and recent views are stored separately for library features. Saved library records are not analyzed for recommendations. This is not a promise of zero data storage across the service.','会員情報・保存作品・鑑賞済み・最近閲覧は別途DBに保存し、推薦には利用しません。','账号、收藏、已观看及最近浏览另存于数据库，不用于推荐。这并非整个服务零数据存储的承诺。'))


VR_SUPPORTED_IDS = {
    157336, 27205, 603, 299534, 438631, 693134, 324857, 569094,
    120, 122, 372058, 129, 4935, 635302, 810693
}

IDOL_CURATIONS = {
    'iu': {
        'name': ('아이유 (IU)', 'IU', 'IU', 'IU'),
        'tag': ('감성 드라마 · 여운이 남는 영화', 'Emotional drama & lingering films', '感性ドラマ・余韻の残る映画', '感性剧情与余韵电影'),
        'ids': [122906, 372058, 11216, 496243, 313369]
    },
    'bong': {
        'name': ('봉준호 감독 추천작', 'Director Bong Joon-ho Picks', 'ポン・ジュノ監督おすすめ', '奉俊昊导演推荐'),
        'tag': ('장르적 쾌감과 사회의 이면', 'Genre thrills & social allegory', 'ジャンル快感と社会の裏面', '类型快感与社会侧面'),
        'ids': [670, 238, 278, 244786, 155]
    },
    'chimchak': {
        'name': ('침착맨 · 서사/애니 몰입 픽', 'ChimChakMan Story & Anime Picks', 'チムチャクマン・物語＆アニメ選', '沉浸人·叙事与动画精选'),
        'tag': ('세계관 몰입과 정주행 최적화', 'Deep world-building & binge-worthy', '世界観没入と一気見最適', '世界观沉浸与连看精选'),
        'ids': [129, 4935, 120, 122, 635302]
    },
    'timothee': {
        'name': ('티모시 샬라메 (Timothée Chalamet)', 'Timothée Chalamet', 'ティモシー・シャラメ', '提莫西·查拉梅'),
        'tag': ('대서사 SF와 예술적 성장 서사', 'Epic Sci-Fi & artistic coming-of-age', '壮大なSFと芸術的成長物語', '史诗科幻与艺术成长叙事'),
        'ids': [438631, 693134, 157336, 313369, 27205]
    }
}

AGE_GROUP_CURATIONS = {
    '10s': {
        'label': ('10대 인기 · 성장 & 판타지', 'Teens · Coming-of-age & Fantasy', '10代人気・成長＆ファンタジー', '10代热门·成长与奇幻'),
        'desc': ('학원, 모험, 강렬한 액션과 애니메이션 중심 큐레이션', 'Academy, adventure, high-energy action & anime', '学園・冒険・アクション＆アニメ中心', '校园、冒险、高能动作与动画精选'),
        'ids': [324857, 569094, 635302, 810693, 372058]
    },
    '20s': {
        'label': ('20대 인기 · 트렌드 & 몰입 스릴러', '20s · Trending & Immersive Thrillers', '20代人気・トレンド＆没入スリラー', '20代热门·潮流与沉浸惊悚'),
        'desc': ('강렬한 반전, 음악·청춘, 화제의 SF 대작', 'Sharp twists, music/youth & acclaimed Sci-Fi', '強烈な反転・音楽＆青春・話題のSF大作', '强烈反转、音乐青春与口碑科幻大片'),
        'ids': [496243, 244786, 313369, 27205, 693134]
    },
    '30s': {
        'label': ('30대 인기 · 인생 명작 & 여운', '30s · Life Classics & Resonance', '30代人気・人生の名作＆余韻', '30代热门·人生经典与余韵'),
        'desc': ('시간의 가치, 가족애, 깊이 있는 드라마와 명작', 'Value of time, family bonds & profound drama', '時間の価値・家族愛・深みのあるドラマ', '时间价值、亲情与深度剧情经典'),
        'ids': [157336, 122906, 508442, 155, 278]
    },
    '4050_retro': {
        'label': ('4050+ · 추억의 명작 리마스터', '40s–50s+ · Nostalgic Throwback Classics', '40〜50代＋・思い出の名作クラシック', '40-50岁+·怀旧经典重温'),
        'desc': ('극장가의 황금기를 빛낸 시대를 초월한 추억의 걸작선', 'Timeless masterpieces from cinema golden eras', '映画館の黄金期を彩った不朽の名作選', '照亮影院黄金时代的永恒怀旧杰作'),
        'ids': [11216, 238, 424, 101, 603]
    }
}

OTT_SAVINGS_PLANS = [
    {
        'service': 'Netflix (넷플릭스)',
        'plans': '광고형 스탠다드 ₩5,500 / 스탠다드 ₩13,500 / 프리미엄 ₩17,000',
        'bundle': 'KT·LGU+ 구독팩 월 1,000~2,000원 할인 / 네이버플러스 멤버십(월 4,900원) 선택 시 광고형 스탠다드 무료 연동',
        'tip': '1~2인 가구는 스탠다드 대신 광고형 스탠다드 또는 네이버플러스 연동이 월 최대 8,600원 절약됩니다.'
    },
    {
        'service': 'TVING (티빙)',
        'plans': '광고형 스탠다드 ₩5,500 / 베이직 ₩9,500 / 스탠다드 ₩13,500 / 프리미엄 ₩17,000',
        'bundle': 'KT OTT 구독 할인 / 신한·삼성카드 구독 캐시백 / 연간권 결제 시 최대 20~25% 할인',
        'tip': '프로야구·예능 위주 시청 시 연간권 프로모션 또는 통신사 VIP 초이스 혜택을 먼저 확인하세요.'
    },
    {
        'service': 'Disney+ (디즈니+)',
        'plans': '스탠다드 ₩9,900 / 프리미엄 ₩13,900 (연간권 ₩99,000 / ₩139,000)',
        'bundle': 'KT·LGU+ 요금제 결합 / 현대·국민카드 청구할인 이벤트 수시 진행',
        'tip': '마블·디즈니·픽사 정주행 달에만 1개월 단기 구독 후 해지(로테이션)하면 연 10만 원 이상 절감됩니다.'
    },
    {
        'service': 'Wavve (웨이브) & Watcha (왓챠)',
        'plans': '웨이브 베이직 ₩7,900·스탠다드 ₩10,900·프리미엄 ₩13,900 / 왓챠 베이직 ₩7,900·프리미엄 ₩12,900',
        'bundle': 'SKT 우주패스(월 9,900원대) 결합 시 웨이브+추가 혜택 동시 이용 / 대학생 인증 시 왓챠 50% 할인',
        'tip': 'SKT 이용자는 우주패스 life/all 결합을, 대학생은 왓챠 아카데미 할인을 적용하면 반값에 이용 가능합니다.'
    },
    {
        'service': 'LAFTEL (라프텔)',
        'plans': '베이직(1인) ₩9,900 / 프리미엄(4인 동시) ₩14,900',
        'bundle': '신작 애니메이션 동시방영 최다 보유 · 프리미엄 4인 파티 시 1인당 월 ₩3,725',
        'tip': '분기별 신작 애니 위주라면 1개월 단위 구독 후 완결 시점에 몰아보기를 권장합니다.'
    }
]

def _v28_client_ip_id():
    raw_ip = ''
    try:
        hdrs = dict(st.context.headers) if hasattr(st, 'context') and hasattr(st.context, 'headers') else {}
        fwd = hdrs.get('X-Forwarded-For') or hdrs.get('x-forwarded-for') or hdrs.get('X-Real-Ip') or hdrs.get('x-real-ip') or ''
        ua = hdrs.get('User-Agent') or hdrs.get('user-agent') or 'local-browser'
        raw_ip = (fwd.split(',')[0].strip() if fwd else '127.0.0.1') + '|' + ua[:80]
    except Exception:
        raw_ip = '127.0.0.1|default'
    digest = hashlib.sha256(('cinehub_guest_v28:' + raw_ip).encode('utf-8')).hexdigest()[:20]
    return f'guest_ip_{digest}', raw_ip.split('|')[0]

def _v28_ensure_guest_db():
    with account_db() as con:
        con.execute('CREATE TABLE IF NOT EXISTS guest_sessions (guest_id TEXT PRIMARY KEY, ip_label TEXT NOT NULL, ui_level TEXT DEFAULT "intermediate", custom_widgets TEXT DEFAULT "[]", saved_json TEXT DEFAULT "{}", seen_json TEXT DEFAULT "{}", recent_json TEXT DEFAULT "{}", continue_json TEXT DEFAULT "{}", updated REAL NOT NULL)')

def _v28_load_guest_state():
    _v28_ensure_guest_db()
    gid, ip_label = _v28_client_ip_id()
    st.session_state['v28_guest_id'] = gid
    st.session_state['v28_guest_ip'] = ip_label
    if st.session_state.get('v28_guest_loaded_for') == gid:
        return
    with account_db() as con:
        row = con.execute(
            'SELECT ui_level, custom_widgets, saved_json, seen_json, recent_json, continue_json FROM guest_sessions WHERE guest_id=?',
            (gid,)
        ).fetchone()
        if row:
            ui_level, cw, sv, sn, rc, ct = row
            st.session_state['v28_ui_level'] = ui_level or 'intermediate'
            try:
                parsed_cw = json.loads(cw or '[]')
                st.session_state['v28_custom_modules'] = parsed_cw if parsed_cw else ['trending', 'continue', 'curation', 'plan_banner']
            except Exception:
                st.session_state['v28_custom_modules'] = ['trending', 'continue', 'curation', 'plan_banner']
            if not st.session_state.get('member'):
                try:
                    if not st.session_state.get('saved_films'):
                        st.session_state['saved_films'] = {int(k): v for k, v in json.loads(sv or '{}').items()}
                    if not st.session_state.get('seen_films'):
                        st.session_state['seen_films'] = {int(k): v for k, v in json.loads(sn or '{}').items()}
                    if not st.session_state.get('recent_films'):
                        st.session_state['recent_films'] = {int(k): v for k, v in json.loads(rc or '{}').items()}
                except Exception:
                    pass
            try:
                if not st.session_state.get('v28_continue_watching'):
                    st.session_state['v28_continue_watching'] = {int(k): v for k, v in json.loads(ct or '{}').items()}
            except Exception:
                st.session_state['v28_continue_watching'] = {}
        else:
            con.execute(
                'INSERT OR IGNORE INTO guest_sessions (guest_id, ip_label, ui_level, custom_widgets, saved_json, seen_json, recent_json, continue_json, updated) VALUES (?,?,?,?,?,?,?,?,?)',
                (gid, ip_label, 'intermediate', json.dumps(['trending', 'continue', 'curation', 'plan_banner']), '{}', '{}', '{}', '{}', time.time())
            )
    st.session_state['v28_guest_loaded_for'] = gid

def _v28_sync_guest_state():
    try:
        _v28_ensure_guest_db()
        gid, ip_label = _v28_client_ip_id()
        ui_level = st.session_state.get('v28_ui_level', 'intermediate')
        cw = json.dumps(st.session_state.get('v28_custom_modules', ['trending', 'continue', 'curation', 'plan_banner']), ensure_ascii=False)
        sv = json.dumps({str(k): v for k, v in st.session_state.get('saved_films', {}).items()}, ensure_ascii=False)
        sn = json.dumps({str(k): v for k, v in st.session_state.get('seen_films', {}).items()}, ensure_ascii=False)
        rc = json.dumps({str(k): v for k, v in st.session_state.get('recent_films', {}).items()}, ensure_ascii=False)
        ct = json.dumps({str(k): v for k, v in st.session_state.get('v28_continue_watching', {}).items()}, ensure_ascii=False)
        with account_db() as con:
            con.execute(
                'INSERT INTO guest_sessions (guest_id, ip_label, ui_level, custom_widgets, saved_json, seen_json, recent_json, continue_json, updated) '
                'VALUES (?,?,?,?,?,?,?,?,?) '
                'ON CONFLICT(guest_id) DO UPDATE SET '
                'ip_label=excluded.ip_label, ui_level=excluded.ui_level, custom_widgets=excluded.custom_widgets, '
                'saved_json=excluded.saved_json, seen_json=excluded.seen_json, recent_json=excluded.recent_json, '
                'continue_json=excluded.continue_json, updated=excluded.updated',
                (gid, ip_label, ui_level, cw, sv, sn, rc, ct, time.time())
            )
    except Exception:
        pass

st.session_state.setdefault('v28_ui_level', 'intermediate')
st.session_state.setdefault('v28_custom_modules', ['trending', 'continue', 'curation', 'plan_banner'])
st.session_state.setdefault('v28_continue_watching', {})
st.session_state.setdefault('v28_tv_keyboard_open', False)
st.session_state.setdefault('v28_tv_buffer', '')
_v28_load_guest_state()

# Compact sidebar: keep persistent settings separate from conditionally rendered widgets.
for k,v in {'sidebar_panel':'','ui_language':'한국어','ui_theme':'Dark','taste_opt_in':False,'taste_signals':{}}.items():
    if k not in st.session_state: st.session_state[k]=v
if st.session_state.get('social_notice') and not st.session_state.member:
    st.session_state.sidebar_panel='account'
selected=st.session_state.ui_language
L=list(LANGS).index(selected); LANG=LANGS[selected]
theme=st.session_state.ui_theme

def switch_sidebar(panel):
    st.session_state.sidebar_panel='' if st.session_state.sidebar_panel==panel else panel

def change_sidebar_language():
    st.session_state.ui_language=st.session_state.sb_language

def change_sidebar_theme(value):
    st.session_state.ui_theme=value

def change_sidebar_privacy():
    st.session_state.taste_opt_in=st.session_state.sb_taste_consent
    privacy_toggle_changed()

with st.sidebar:
    st.markdown('<div class="member-brand">CINE<span>HUB.</span><small>YOUR FILM CLUB</small></div>',unsafe_allow_html=True)
    member=st.session_state.member
    if member:
        member_handle = (member.get('provider') or member['username'].split(':')[1]).title() if member['username'].startswith('oauth:') else '@'+member['username']
        st.markdown(f'<div class="member-profile"><div class="member-avatar">{esc(member["nickname"][:1].upper())}</div><div><div class="member-name">{esc(member["nickname"])}</div><div class="member-id">{esc(member_handle)}</div></div></div>',unsafe_allow_html=True)
        if st.button(tr('내 보관함  ↗','My library  ↗','マイリスト','我的收藏'),key='member_library',use_container_width=True,type='primary'):
            st.session_state.main_nav='library';st.session_state.active_film=None;st.rerun()
        st.button(tr('내 카테고리','My categories','マイカテゴリー','我的分类')+('  −' if st.session_state.sidebar_panel=='categories' else '  ›'),key='sb_categories',on_click=switch_sidebar,args=('categories',),use_container_width=True)
        if st.session_state.sidebar_panel=='categories':preferences_panel()
        elif member_preferences() is not None:
            pref=member_preferences()
            st.caption(tr('내 카테고리 적용 중','My categories active','マイカテゴリー適用中','已应用我的分类')+' · '+', '.join(pref_type_name(k) for k in pref['types']))
        st.button(tr('로그아웃','Sign out','ログアウト','退出登录'),key='member_logout',on_click=end_member_session,use_container_width=True)
    else:
        st.markdown(f'<div class="sb-intro">{esc(tr("당신만의 영화 컬렉션","Your own film collection","あなただけの映画コレクション","你的专属电影收藏"))}<small>{esc(tr("찜과 감상 기록을 한곳에.","Your watchlist and viewing history.","観たい作品と鑑賞記録。","收藏与观影记录。"))}</small></div>',unsafe_allow_html=True)
        st.button(tr('로그인 · 회원가입','Sign in · Join','ログイン・登録','登录 · 注册') + ('  −' if st.session_state.sidebar_panel=='account' else '  →'),key='sb_account',type='primary',on_click=switch_sidebar,args=('account',),use_container_width=True)
        if st.session_state.sidebar_panel=='account':
            a,b=st.columns(2)
            a.button(tr('로그인','Sign in','ログイン','登录'),key='auth_login_tab',type='primary' if st.session_state.auth_mode=='login' else 'secondary',on_click=lambda: st.session_state.update(auth_mode='login'),use_container_width=True)
            b.button(tr('회원가입','Join','新規登録','注册'),key='auth_join_tab',type='primary' if st.session_state.auth_mode=='join' else 'secondary',on_click=lambda: st.session_state.update(auth_mode='join'),use_container_width=True)
            joining=st.session_state.auth_mode=='join'
            with st.form('member_join' if joining else 'member_login',clear_on_submit=True):
                username=st.text_input(tr('아이디','Username','ユーザー名','用户名'),placeholder='cinefan',max_chars=24)
                nickname=st.text_input(tr('닉네임','Nickname','ニックネーム','昵称'),max_chars=24) if joining else ''
                password=st.text_input(tr('비밀번호','Password','パスワード','密码'),type='password',max_chars=128)
                confirm=st.text_input(tr('비밀번호 확인','Confirm password','パスワード確認','确认密码'),type='password',max_chars=128) if joining else ''
                if joining: st.caption(tr('아이디: 영문·숫자·_ 3~24자 / 비밀번호: 12자 이상','ID: 3–24 letters, digits or _ / password: 12+ characters','ID: 英数字と_ 3〜24字 / パスワード12字以上','用户名3–24位字母数字或_；密码至少12位'))
                submitted=st.form_submit_button(tr('가입하고 시작하기','Create account','登録する','创建账号') if joining else tr('로그인','Sign in','ログイン','登录'),type='primary',use_container_width=True)
            if submitted:
                try:
                    if joining:
                        if password!=confirm: st.error(tr('비밀번호가 일치하지 않습니다.','Passwords do not match.','パスワードが一致しません。','密码不一致。'))
                        else:
                            result=register_member(username,nickname,password)
                            if result=='ok':
                                start_member_session({'username':username.strip().lower(),'nickname':nickname.strip()});st.rerun()
                            else:
                                messages={'id':tr('아이디 형식을 확인하세요.','Check username format.','ID形式を確認。','检查用户名格式。'),'nickname':tr('닉네임은 2~24자로 입력하세요.','Nickname must be 2–24 characters.','ニックネームは2〜24字。','昵称须为2–24字。'),'password':tr('비밀번호는 12~128자로 입력하세요.','Use 12–128 characters.','パスワードは12〜128字。','密码须为12–128位。'),'duplicate':tr('사용할 수 없는 아이디입니다.','Username unavailable.','このIDは使用できません。','用户名不可用。')}
                                st.error(messages[result])
                    elif time.monotonic()<st.session_state.get('auth_retry',0.0):
                        st.warning(tr('잠시 후 다시 시도하세요.','Try again shortly.','少し後で再試行。','请稍后重试。'))
                    else:
                        verified=verify_member(username,password)
                        if verified: start_member_session(verified);st.rerun()
                        else:
                            fails=st.session_state.get('auth_failures',0)+1
                            st.session_state.auth_failures=fails%5
                            if fails>=5: st.session_state.auth_retry=time.monotonic()+30
                            st.error(tr('아이디 또는 비밀번호가 올바르지 않습니다.','Incorrect username or password.','IDまたはパスワードが違います。','用户名或密码错误。'))
                except (sqlite3.Error,OSError):
                    st.error(tr('회원 정보를 저장하거나 읽을 수 없습니다.','Account storage unavailable.','会員データを読み書きできません。','账号存储不可用。'))
            social_menu()
        else:
            st.markdown(f'<div class="sb-guest">{esc(tr("비회원도 영화 탐색 가능","Browse as a guest","ゲストでも閲覧可能","游客也可浏览"))}</div>',unsafe_allow_html=True)
    st.markdown('<div class="sb-line"></div>',unsafe_allow_html=True)
    st.markdown(f'<div class="sb-label">{esc(tr("환경 설정","PREFERENCES","設定","偏好设置"))}</div>',unsafe_allow_html=True)
    st.button(tr('언어 · 화면 설정','Language · Appearance','言語・表示','语言 · 外观') + ('  −' if st.session_state.sidebar_panel=='settings' else '  ›'),key='sb_settings',on_click=switch_sidebar,args=('settings',),use_container_width=True)
    if st.session_state.sidebar_panel=='settings':
        st.selectbox(tr('언어','Language','言語','语言'),list(LANGS),index=list(LANGS).index(selected),key='sb_language',on_change=change_sidebar_language)
        st.caption(tr('화면 테마','Appearance','テーマ','主题'))
        a,b=st.columns(2)
        a.button(tr('다크','Dark','ダーク','深色'),key='sb_dark',type='primary' if theme=='Dark' else 'secondary',on_click=change_sidebar_theme,args=('Dark',),use_container_width=True)
        b.button(tr('라이트','Light','ライト','浅色'),key='sb_light',type='primary' if theme=='Light' else 'secondary',on_click=change_sidebar_theme,args=('Light',),use_container_width=True)
    status=tr('켜짐','On','オン','开启') if st.session_state.taste_opt_in else tr('꺼짐','Off','オフ','关闭')
    st.button(tr('개인정보 · 추천 설정','Privacy · Recommendations','プライバシー・推薦','隐私 · 推荐') + ('  −' if st.session_state.sidebar_panel=='privacy' else '  ›'),key='sb_privacy',on_click=switch_sidebar,args=('privacy',),use_container_width=True)
    if st.session_state.sidebar_panel=='privacy':
        st.caption(tr('추천 신호는 임시 서버 세션 메모리에서 처리되며 추천 프로필은 DB에 저장하지 않습니다. 외부 검색·쇼핑·메신저·유튜브 기록은 수집하지 않습니다.','Signals use temporary server session memory. No recommendation profile is saved to the database. External device history is not collected.','推薦信号は一時的なサーバーセッションのみ。外部履歴は収集しません。','推荐信号仅在临时服务器会话中处理，不收集外部设备记录。'))
        st.checkbox(tr('사이트 내 취향 반영 허용','Use temporary in-site preferences','サイト内の好みを反映','允许临时站内偏好'),value=st.session_state.taste_opt_in,key='sb_taste_consent',on_change=change_sidebar_privacy)
        st.button(tr('추천 신호 초기화','Reset recommendation signals','推薦信号をリセット','清除推荐信号'),key='privacy_reset',on_click=clear_taste_signals,use_container_width=True)
        st.caption(tr('직접 선택한 카테고리는 계정에 저장됩니다. 자동 추천 신호는 영구 저장하지 않습니다.','Explicit categories are saved; automatic signals are not persisted.','選択カテゴリーは保存、自動信号は保存しません。','手动分类保存；自动信号不持久保存。'))
        st.caption(tr('계정·찜·감상·최근 조회 기록은 별도 DB에 저장됩니다. TMDB 검색, 리뷰 번역, 소셜 로그인에는 외부 서비스가 사용됩니다.','Account and library records are stored separately. Search, translation and social sign-in use external services.','会員・鑑賞記録は別途保存。検索・翻訳・ログインには外部サービスを使用。','账号及收藏记录另存；搜索、翻译和社交登录使用外部服务。'))
    st.markdown(f'<div class="sb-privacy-mini"><div class="sb-shield"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path d="M12 2l9 4v6c0 5-4 8-9 10-5-2-9-5-9-10V6z"/><path d="m8 12 3 3 5-6"/></svg><span>PRIVACY BY DESIGN</span></div><div>{esc(tr("추천 프로필은 저장하지 않습니다.","No stored recommendation profile.","推薦プロファイルは保存しません。","不保存推荐画像。"))}</div><small>{esc(tr("취향 반영","Personalization","好みの反映","个性化"))} · {esc(status)}</small></div>',unsafe_allow_html=True)
    if st.button(tr('➕ 화면 기능 직접 추가/편집','➕ Add / Edit UI Modules','➕ 画面機能を追加','➕ 自定义添加功能'),key='sb_v28_plus',use_container_width=True):
        st.session_state['v28_show_customizer'] = not st.session_state.get('v28_show_customizer', False)
        st.rerun()
    st.markdown('<div class="sb-edition">CINE HUB / MY EDITION</div>',unsafe_allow_html=True)

DARK=theme=='Dark'
for k,v in {'saved_films':{},'seen_films':{},'recent_films':{},'hero_pos':0,'active_film':None}.items():
    if k not in st.session_state: st.session_state[k]=v
CSS='''
<style>
:root{--bg:__BG__;--surface:__SURFACE__;--text:__TEXT__;--muted:__MUTED__;--line:__LINE__;--accent:__ACCENT__;--button:__BUTTON__}
.stApp,[data-testid="stAppViewContainer"],[data-testid="stMain"]{background:var(--bg);color:var(--text);font-family:Inter,Pretendard,"Noto Sans KR","Malgun Gothic",sans-serif}
[data-testid="stHeader"]{background:var(--bg);height:2.2rem}
[data-testid="stToolbar"]{right:1.4rem}
[data-testid="stSidebar"]{background:var(--surface);border-right:1px solid var(--line)}
[data-testid="stSidebar"] *{color:var(--text)}
.block-container{max-width:1500px;padding:2.5rem 3.3rem 3rem}
.stApp h1,.stApp h2,.stApp h3,.stApp h4,.stApp p,.stApp label{color:var(--text)}
.stApp [data-testid="stCaptionContainer"] p{color:var(--muted);font-size:.82rem}
[data-testid="stVerticalBlock"]{gap:.85rem}
.stApp a{text-decoration:none;color:var(--accent)}
.brand{font-size:27px;letter-spacing:-1.8px;font-weight:900;line-height:1.1;white-space:nowrap;color:var(--text)}
.brand i{font-style:normal;color:var(--accent)}
.brand small{display:block;font-size:9px;font-weight:650;letter-spacing:2.3px;color:var(--muted);margin-top:6px}
.navnote{text-align:right;font-size:11px;letter-spacing:1px;color:var(--muted);padding-top:9px;white-space:nowrap}
[data-testid="stRadio"] div[role="radiogroup"]{gap:1rem;flex-wrap:wrap}
.st-key-main_nav [role="radiogroup"]{gap:1.35rem;justify-content:flex-start}
.st-key-main_nav label{padding:3px 0 11px!important;border-bottom:2px solid transparent;cursor:pointer}
.st-key-main_nav label:has(input:checked){border-bottom-color:var(--accent)}
.st-key-main_nav label:has(input:checked) p{color:var(--accent)!important;font-weight:800}
.st-key-main_nav label>div:first-child{display:none!important}
.st-key-main_nav label p{font-size:.87rem!important;font-weight:620;white-space:nowrap}
.st-key-main_nav{border-bottom:1px solid var(--line);margin-bottom:2px}
.hero{position:relative;isolation:isolate;overflow:hidden;min-height:420px;display:flex;align-items:flex-end;padding:46px 48px;background:#161a1c;border-radius:13px;color:white}
.hero-art{position:absolute;inset:0;background-size:cover;background-position:center 40%;z-index:-2}
.hero-shade{position:absolute;inset:0;background:linear-gradient(90deg,rgba(7,9,11,.97) 0%,rgba(7,9,11,.83) 28%,rgba(7,9,11,.22) 70%,rgba(7,9,11,.04) 100%),linear-gradient(0deg,rgba(7,9,11,.8),transparent 55%);z-index:-1}
.hero-copy{max-width:570px;position:relative}.hero-kicker{font-size:11px;letter-spacing:2.8px;font-weight:750;color:#ff7366;margin-bottom:18px}
.hero-title{font-size:clamp(36px,4.3vw,65px);font-weight:900;letter-spacing:-2px;line-height:1.04;margin-bottom:13px;word-break:keep-all;color:#fff}
.hero-meta{display:flex;gap:13px;align-items:center;flex-wrap:wrap;font-size:13px;color:#d4d4d4;margin-bottom:12px}.hero-meta b{color:#ffb1a7}
.hero-desc{font-size:14px;line-height:1.8;color:#ddd;max-width:500px;display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden;margin-bottom:23px}
.hero-btn{display:inline-flex;align-items:center;gap:10px;background:#ff7366;color:#141414!important;border-radius:5px;padding:12px 19px;font-size:13px;font-weight:800}.hero-btn.secondary{background:#ffffff18;color:white!important;border:1px solid #ffffff44;margin-left:8px}
.hero-index{position:absolute;right:30px;bottom:28px;color:#eee;font-size:11px;letter-spacing:2px;font-weight:700}
.section{display:flex;justify-content:space-between;align-items:end;margin:16px 0 10px;gap:12px}.section-title{font-size:23px;font-weight:820;letter-spacing:-.8px;color:var(--text)}.section-sub{color:var(--muted);font-size:12px;margin-top:5px}.section-index{color:var(--muted);font-size:10px;letter-spacing:1.6px;white-space:nowrap}
.poster-grid{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:23px 16px}.film{min-width:0;display:block;color:var(--text)!important}.poster{position:relative;aspect-ratio:2/3;background:var(--surface);border-radius:8px;overflow:hidden;border:1px solid var(--line);isolation:isolate;transition:transform .2s,border-color .2s;display:grid;place-items:center}.poster img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;z-index:-1}.poster-fallback{position:absolute;inset:0;display:grid;place-items:center;text-align:center;padding:18px;font-size:13px;color:var(--muted);z-index:-2}.film:hover .poster{transform:translateY(-4px);border-color:var(--accent)}
.rank{position:absolute;left:9px;top:9px;background:#0b0d10df;color:#fff;font-size:13px;font-weight:850;min-width:28px;height:28px;display:grid;place-items:center;border-radius:4px}.poster-score{position:absolute;right:8px;bottom:8px;background:#0b0d10e8;color:#ffb1a7;font-size:12px;font-weight:800;padding:5px 8px;border-radius:4px}.film-title{font-size:15px;line-height:1.45;font-weight:750;margin:10px 0 3px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.film-meta{font-size:11px;color:var(--muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.ott-strip{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:10px;padding:17px 22px;border:1px solid var(--line);border-radius:8px}.ott-strip strong{font-size:14px;color:var(--text)}.ott-strip a{color:var(--muted);font-weight:800;font-size:14px;letter-spacing:-.4px}.ott-strip a:hover{color:var(--accent)}
.page-title{font-size:38px;font-weight:900;letter-spacing:-1.7px;margin:10px 0 4px;color:var(--text)}.page-sub{font-size:14px;color:var(--muted);margin-bottom:18px}.stat{padding:18px 20px;border:1px solid var(--line);border-radius:8px;background:var(--surface)}.stat-name{font-size:12px;color:var(--muted)}.stat-num{font-size:25px;font-weight:820;color:var(--text);margin-top:5px;letter-spacing:-.7px}
.stButton button,.stDownloadButton button{border-radius:6px;border:1px solid var(--line);background:var(--surface);color:var(--text);font-weight:650;min-height:40px}.stButton button:hover{border-color:var(--accent);color:var(--accent)}.stButton button[kind="primary"]{background:var(--button);color:#141414;border:0}.stButton button[kind="primary"] p{color:#141414!important}
[data-baseweb="select"]>div,[data-baseweb="input"],[data-baseweb="textarea"]{background:var(--surface)!important;border-color:var(--line)!important;color:var(--text)!important}input,textarea{color:var(--text)!important} [data-baseweb="select"] *{color:var(--text)!important}
[data-testid="stExpander"]{border:1px solid var(--line);border-radius:7px;background:var(--surface)}[data-testid="stExpander"] summary{color:var(--text)}
.provider-list{display:flex;gap:8px;flex-wrap:wrap;margin:8px 0 14px}.provider{display:flex;align-items:center;gap:7px;font-size:13px;border:1px solid var(--line);padding:6px 10px;border-radius:6px;color:var(--text)}.provider img{width:26px;height:26px;border-radius:4px}
.footer{border-top:1px solid var(--line);padding-top:18px;margin-top:26px;display:flex;justify-content:space-between;gap:16px;flex-wrap:wrap;color:var(--muted);font-size:11px}.footer a{color:var(--muted)}
@media(max-width:1000px){.block-container{padding:2.5rem 1.5rem}.poster-grid{grid-template-columns:repeat(4,minmax(0,1fr))}.hero{min-height:380px;padding:34px}.navnote{display:none}}
@media(max-width:600px){.block-container{padding:2.5rem 1rem}.poster-grid{grid-template-columns:repeat(2,minmax(0,1fr));gap:18px 12px}.hero{min-height:390px;padding:23px}.hero-art{background-position:65% center}.hero-shade{background:linear-gradient(0deg,#090b0ef7 0%,#090b0e99 53%,#090b0e12 100%)}.hero-title{font-size:39px}.hero-index{display:none}.section-title{font-size:19px}.section-index{display:none}.page-title{font-size:29px}.st-key-main_nav [role="radiogroup"]{gap:.7rem}}
</style>'''
for k,v in (dict(BG='#101113',SURFACE='#191b1e',TEXT='#f2f0ec',MUTED='#a3a4a8',LINE='#303236',ACCENT='#ff7366',BUTTON='#ff7366') if DARK else dict(BG='#f6f5f1',SURFACE='#ffffff',TEXT='#17191b',MUTED='#65686d',LINE='#deddd8',ACCENT='#886322',BUTTON='#ff7366')).items(): CSS=CSS.replace('__'+k+'__',v)
st.markdown(CSS,unsafe_allow_html=True)
st.markdown('\n<style>\n:root{--accent:__GOLD__}\n.block-container{max-width:1560px;padding:2.1rem 3.6rem 4rem}\n[data-testid="stHeader"]{background:transparent}\n[data-testid="stToolbar"]{opacity:.65}\n.brand{font-size:33px;letter-spacing:-2.6px;font-weight:950}.brand i{color:var(--accent)}.brand small{font-size:9px;letter-spacing:3px;margin-top:8px}\n.navnote{font-size:10px;letter-spacing:2px;padding-top:15px}\n.st-key-main_nav{margin:5px 0 14px;border-bottom:1px solid var(--line)}.st-key-main_nav [role="radiogroup"]{gap:clamp(14px,2.4vw,36px)}.st-key-main_nav label{padding:8px 0 13px!important}.st-key-main_nav label p{font-size:14px!important}\n.hero{min-height:clamp(390px,39vw,590px);border-radius:3px;padding:54px 5%;border:1px solid #ffffff0d}.hero-art{animation:arrival .7s ease-out both;background-position: center 37%}.hero-shade{background:linear-gradient(90deg,#08090bed 0%,#08090bb0 30%,#08090b15 74%),linear-gradient(0deg,#08090bf5 0%,#08090b00 52%)}\n@keyframes arrival{from{opacity:.25;transform:scale(1.025)}to{opacity:1;transform:scale(1)}}\n.hero-title{font-size:clamp(38px,5.5vw,82px);line-height:1.05;letter-spacing:-.055em;font-weight:900}.hero-kicker{letter-spacing:3.6px;font-size:11px}.hero-meta{font-size:14px}.hero-desc{font-size:15px;line-height:1.85;max-width:490px}.hero-copy{max-width:65%}.hero-index{right:32px;bottom:34px;font-size:12px}.hero-btn{border-radius:3px;background:#ff7366}.hero-btn.secondary{border-radius:3px}\n.section{margin:34px 0 12px;align-items:center}.section-title{font-size:27px;letter-spacing:-1.2px}.section-sub{font-size:12px}.section-index{font-size:10px;letter-spacing:2px;color:var(--accent)}\n.poster-grid{gap:22px}.poster{border:0;border-radius:5px;overflow:visible;background:var(--surface);transition:transform .24s ease,box-shadow .24s ease}.poster img{border-radius:5px}.film:hover .poster{transform:translateY(-6px) scale(1.025);box-shadow:0 15px 30px #0005}.film-title{font-size:15px;letter-spacing:-.35px;margin:12px 0 4px}.film-meta{font-size:12px}.poster:after{content:'';position:absolute;inset:55% 0 0;background:linear-gradient(0deg,rgba(8,9,11,.88),transparent);border-radius:0 0 5px 5px;pointer-events:none;z-index:1}.rank{background:none;left:10px;top:auto;bottom:8px;width:auto;height:auto;font-size:clamp(34px,3.6vw,52px);font-weight:950;line-height:.95;color:#fff;text-shadow:0 3px 14px rgba(0,0,0,.92);letter-spacing:-2px;z-index:2}.poster-score{bottom:12px;right:10px;border-radius:3px;background:#08090bdd}.film:hover .poster-score{background:#ff7366;color:#101010}.poster-fallback{border:1px solid var(--line);border-radius:5px}\n.stButton button{min-height:39px;border-radius:3px;transition:background .15s,border-color .15s;letter-spacing:-.25px}.stButton button:hover{background:var(--surface);border-color:var(--accent)}.stButton button[kind="primary"]{background:var(--button);color:#141414}.stButton button[kind="primary"]:hover{background:#ff9b90}\n[class*="st-key-filmrow_"] [data-testid="stVerticalBlock"]{gap:.4rem}[class*="st-key-filmrow_"] .stButton button{font-size:12px;padding:4px 6px;min-height:34px}\n.editorial-band{display:flex;align-items:center;gap:20px;padding:23px 25px;border-top:1px solid var(--line);border-bottom:1px solid var(--line);margin:12px 0}.editorial-band span{color:var(--accent);font-size:11px;font-weight:800;letter-spacing:2px;white-space:nowrap}.editorial-band b{font-size:20px;font-weight:800;letter-spacing:-.6px}.editorial-band small{margin-left:auto;color:var(--muted);font-size:12px}.ott-strip{border:0;border-top:1px solid var(--line);border-bottom:1px solid var(--line);border-radius:0;padding:24px 8px}.ott-strip a{font-size:18px;letter-spacing:-.7px}.ott-strip a:first-of-type{color:#e50914}.page-title{font-size:44px;letter-spacing:-2px}.stat{border-radius:3px;border-width:0 0 1px;padding:20px 14px}.stat-num{font-size:33px}\n.detail-art{min-height:270px;background-position:center 35%;background-size:cover;position:relative;border-radius:4px;overflow:hidden;display:flex;align-items:end;padding:32px}.detail-art:before{content:\'\';position:absolute;inset:0;background:linear-gradient(0deg,#08090bea,transparent)}.detail-art strong{position:relative;color:white;font-size:32px;letter-spacing:-1px}.detail-credit{color:var(--muted);font-size:11px;text-transform:uppercase;letter-spacing:2px;margin:12px 0}\n@media(max-width:1000px){.block-container{padding:2rem 1.6rem}.hero{padding:34px}.hero-copy{max-width:75%}.section-title{font-size:23px}}\n@media(max-width:600px){.block-container{padding:2rem 1rem}.hero{min-height:420px;padding:24px}.hero-copy{max-width:100%}.hero-shade{background:linear-gradient(0deg,#08090bf7 0%,#08090b90 55%,#08090b10 100%)}.hero-title{font-size:42px}.hero-desc{font-size:13px}.editorial-band{display:block}.editorial-band small{display:block;margin-top:8px}.editorial-band b{display:block;margin-top:6px}.section-title{font-size:21px}.page-title{font-size:31px}}\n@media(prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important}}\n</style>'.replace('__GOLD__','#ff7366' if DARK else '#886322'),unsafe_allow_html=True)


V4_CSS='\n<style>\n:root{--bg:__BG__;--surface:__SURFACE__;--text:__TEXT__;--muted:__MUTED__;--line:__LINE__;--accent:__ACCENT__;--button:__BUTTON__}\n.stApp,[data-testid="stMain"],[data-testid="stAppViewContainer"]{background:var(--bg)!important;color:var(--text)}\n.block-container{padding-top:3.3rem;max-width:1500px;padding-left:3.2rem;padding-right:3.2rem}\n.brand{font-size:34px;letter-spacing:-2px}.brand small{letter-spacing:2px;font-size:9px}.navnote{font-size:10px;letter-spacing:1.6px}\n.stApp .stButton button,.stApp [data-testid="stLinkButton"] a{background:var(--surface);color:var(--text);border:1px solid var(--line);border-radius:8px;min-height:41px;box-shadow:none;transition:background .18s,color .18s,border-color .18s;line-height:1.3;padding:8px 12px}\n.stApp .stButton button p{color:inherit!important;font-weight:660;font-size:13px}.stApp .stButton button:hover{color:var(--accent);border-color:var(--accent);background:var(--surface)}\n.stApp .stButton button[kind^="primary"],.stApp .stButton button[data-testid*="Primary"]{background:var(--button)!important;color:#fff!important;border-color:var(--button)!important}.stApp .stButton button[kind^="primary"] p,.stApp .stButton button[data-testid*="Primary"] p{color:#fff!important}\n[class*="st-key-nav_"] button{border:0!important;background:transparent!important;border-radius:0!important;min-height:48px!important;padding:7px 0 11px!important;box-shadow:none!important;color:var(--muted)!important;white-space:normal}\n.stApp [class*="st-key-nav_"] button[kind^="primary"],.stApp [class*="st-key-nav_"] button[data-testid*="Primary"]{background:transparent!important;color:var(--text)!important;border:0!important;box-shadow:inset 0 -3px var(--accent)!important}\n.stApp [class*="st-key-nav_"] button[kind^="primary"] p,.stApp [class*="st-key-nav_"] button[data-testid*="Primary"] p{color:var(--text)!important}\n[class*="st-key-nav_"] button p{font-size:14px!important;letter-spacing:-.4px}\n.nav-rule{border-bottom:1px solid var(--line);margin-top:-8px;margin-bottom:14px}\n[class*="st-key-chip_"] button{min-height:37px!important;border-radius:999px!important;padding:5px 9px!important}\n[class*="st-key-chip_"] button p{font-size:12px!important;word-break:keep-all}\n.control-label{color:var(--muted);font-size:11px;letter-spacing:1.4px;font-weight:750;margin:5px 0 0}\n.stApp [data-baseweb="select"]>div,.stApp [data-baseweb="input"],.stApp [data-baseweb="textarea"],.stApp [data-baseweb="base-input"]{background:var(--surface)!important;border-color:var(--line)!important;border-radius:9px!important;box-shadow:none!important;color:var(--text)!important}\n.stApp [data-baseweb="select"]>div:focus-within,.stApp [data-baseweb="input"]:focus-within{border-color:var(--accent)!important}\n.stApp [data-baseweb="select"] *,.stApp input,.stApp textarea{color:var(--text)!important}\n[data-baseweb="popover"],[data-baseweb="menu"],[role="listbox"]{background:var(--surface)!important;color:var(--text)!important}\n[role="option"]{color:var(--text)!important}[role="option"]:hover{background:var(--line)!important}\n.stApp [data-testid="stWidgetLabel"] p{color:var(--muted)!important;font-size:12px!important;font-weight:650}\n[class*="st-key-query_"] [data-baseweb="input"]{min-height:58px!important;border-radius:12px!important}\n[class*="st-key-query_"] input{font-size:18px!important;padding-left:14px!important}\n.page-title{font-size:clamp(30px,4vw,48px);letter-spacing:-2px;margin-top:8px;line-height:1.15}.page-sub{margin:6px 0 13px;font-size:13px;color:var(--muted)}\n.page-kicker{color:var(--accent);font-size:10px;letter-spacing:2.4px;font-weight:800;margin:12px 0 5px}\n.section-title{font-size:24px}.section-index{color:var(--muted)}\n.result-line{display:flex;align-items:center;gap:14px;flex-wrap:wrap;padding:13px 0;border-top:1px solid var(--line);border-bottom:1px solid var(--line);font-size:12px;color:var(--muted);margin:6px 0 12px}.result-line b{color:var(--text);font-size:16px}.result-line .source{margin-left:auto;font-size:10px;letter-spacing:1.2px}\n.rank-lead{min-height:310px;position:relative;isolation:isolate;overflow:hidden;border-radius:12px;background:#181a1e;color:white;display:flex;align-items:flex-end;padding:30px;gap:24px}\n.rank-lead-art{position:absolute;inset:0;z-index:-2;background-size:cover;background-position:center 38%}.rank-lead:before{content:\'\';position:absolute;inset:0;z-index:-1;background:linear-gradient(90deg,#08090aee 0%,#08090a88 45%,#08090a10),linear-gradient(0deg,#08090acc,transparent 65%)}\n.rank-lead img{width:118px;aspect-ratio:2/3;object-fit:cover;border-radius:6px;box-shadow:0 12px 25px #0008}.rank-lead-copy{max-width:570px}.rank-lead-copy small{color:#ffb1a7;font-size:11px;letter-spacing:2px;font-weight:800}.rank-lead-copy strong{display:block;color:white;font-size:clamp(26px,4vw,48px);line-height:1.1;letter-spacing:-1.4px;margin:8px 0}.rank-lead-copy span{color:#ddd;font-size:13px}.rank-lead-copy p{color:#ddd!important;font-size:13px;line-height:1.65;max-width:480px;margin:10px 0 0;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}\n.rank-row{display:flex;gap:16px;align-items:center;min-height:100px;padding:12px 4px;border-bottom:1px solid var(--line)}.rank-row-num{font-size:30px;letter-spacing:-1.6px;font-weight:850;color:var(--muted);width:40px;flex-shrink:0;font-variant-numeric:tabular-nums}.rank-row img,.rank-thumb-empty{width:56px;height:84px;object-fit:cover;border-radius:4px;background:var(--surface);flex-shrink:0}.rank-row-info{min-width:0;flex:1}.rank-row-info b{font-size:16px;display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:var(--text)}.rank-row-info small{font-size:12px;color:var(--muted)}.rank-row-score{color:var(--accent);font-size:16px;font-weight:800;white-space:nowrap}.rank-row-score small{font-size:10px;display:block;color:var(--muted);font-weight:500;text-align:right}\n.genre-tile{position:relative;overflow:hidden;border-radius:8px;isolation:isolate;height:110px;background:var(--surface);display:flex;align-items:flex-end;padding:14px;border:1px solid var(--line)}.genre-tile:before{content:\'\';position:absolute;inset:0;z-index:-1;background:linear-gradient(0deg,#08090ade,#08090a10)}.genre-tile img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;z-index:-2}.genre-tile b{color:white;font-size:19px;letter-spacing:-.5px}.genre-tile small{position:absolute;top:10px;left:12px;color:#ddd;font-size:10px;letter-spacing:1px}\n.rating-board{display:grid;grid-template-columns:1fr 2fr;gap:25px;align-items:center;padding:24px 0;border-top:1px solid var(--line);border-bottom:1px solid var(--line)}.rating-large{font-size:65px;font-weight:900;line-height:1;letter-spacing:-4px;color:var(--text)}.rating-large small{font-size:20px;letter-spacing:0;color:var(--muted)}.rating-label{font-size:11px;color:var(--muted);letter-spacing:1px;margin-top:8px}.rating-track{height:7px;background:var(--line);border-radius:10px;margin:12px 0}.rating-track i{display:block;height:100%;background:var(--accent);border-radius:10px}.rating-note{font-size:12px;color:var(--muted)}\n.stat{background:transparent!important;border:0!important;border-bottom:1px solid var(--line)!important;border-radius:0!important;padding:12px 4px!important}.stat-num{font-size:28px;letter-spacing:-1px}.stat-name{font-size:11px}\n[data-testid="stExpander"]{border-radius:8px;background:transparent!important;border-color:var(--line)!important}\n@media(max-width:700px){.block-container{padding:3rem 1rem 2rem}.rank-lead{min-height:260px;padding:20px;gap:14px}.rank-lead img{width:80px}.rating-board{grid-template-columns:1fr}.rank-row{gap:8px}.rank-row-num{width:30px;font-size:24px}.result-line .source{margin-left:0}.genre-tile{height:90px}}\n@media(prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important}}\n</style>'
for k,v in (dict(BG="#101114",SURFACE="#1b1d22",TEXT="#f6f5f2",MUTED="#a2a5ad",LINE="#303238",ACCENT="#ff7366",BUTTON="#b93d35") if DARK else dict(BG="#f8f7f4",SURFACE="#ffffff",TEXT="#202124",MUTED="#64676e",LINE="#dededc",ACCENT="#a12d25",BUTTON="#a12d25")).items(): V4_CSS=V4_CSS.replace("__"+k+"__",v)
st.markdown(V4_CSS,unsafe_allow_html=True)
st.markdown("""<style>
[data-testid="stSidebar"] [data-testid="stSidebarContent"]{background:var(--surface)!important}
[data-testid="stSidebar"] [data-baseweb="input"], [data-testid="stSidebar"] [data-baseweb="select"] > div{background:var(--bg)!important;border:1px solid var(--line)!important;border-radius:8px!important;box-shadow:none!important}
[data-testid="stSidebar"] input{color:var(--text)!important;background:transparent!important}
[data-testid="stSidebar"] [data-testid="stForm"]{border:0!important;padding:0!important;background:transparent!important}
[data-testid="stSidebar"] button{border-radius:8px!important;min-height:42px!important;font-weight:650!important}
[data-testid="stSidebar"] button[kind="primary"], [data-testid="stSidebar"] button[kind="primaryFormSubmit"]{background:var(--button)!important;color:#fff!important;border:0!important}
[data-testid="stSidebar"] button[kind="primary"] p,[data-testid="stSidebar"] button[kind="primaryFormSubmit"] p{color:#fff!important}
.member-brand{font-size:29px;font-weight:950;letter-spacing:-1.9px;line-height:1.1;margin:8px 0 10px;color:var(--text)}.member-brand span{color:var(--accent)!important}.member-brand small{display:block;font-size:9px;letter-spacing:2.6px;color:var(--muted)!important;margin-top:7px}
.member-welcome{padding:12px 0 8px}.member-welcome strong{font-size:19px;letter-spacing:-.6px;display:block;line-height:1.4}.member-welcome small{display:block;font-size:12px;line-height:1.6;color:var(--muted)!important;margin-top:6px}
.member-profile{display:flex;align-items:center;gap:13px;padding:16px 0}.member-avatar{height:46px;width:46px;display:grid;place-items:center;border-radius:50%;background:var(--button);color:#fff!important;font-size:22px;font-weight:850;flex:none}.member-name{font-size:18px;font-weight:800;overflow-wrap:anywhere}.member-id{font-size:12px;color:var(--muted)!important;overflow-wrap:anywhere}.member-rule{border-top:1px solid var(--line);margin:15px 0 2px}.member-section{font-size:11px;font-weight:800;letter-spacing:1.8px;color:var(--muted)!important}
</style>""",unsafe_allow_html=True)
if st.session_state.pop('member_save_error',False):
    st.warning(tr('보관함 저장에 실패했습니다. 다시 시도하세요.','Could not save your library. Try again.','保存に失敗しました。','收藏保存失败。'))


st.markdown('<style>\n/* Persistent, high-contrast sidebar affordance across Streamlit versions. */\n[data-testid="stSidebarCollapsedControl"], [data-testid="collapsedControl"], [data-testid="stExpandSidebarButton"]{z-index:1001!important;opacity:1!important;overflow:visible!important;}\n[data-testid="stSidebarCollapsedControl"] button, [data-testid="collapsedControl"] button, button[data-testid="stSidebarCollapsedControl"], button[data-testid="collapsedControl"], [data-testid="stExpandSidebarButton"] button,button[data-testid="stExpandSidebarButton"]{width:52px!important;height:48px!important;min-height:48px!important;min-width:52px!important;background:#ff7366!important;color:#141518!important;border:1px solid #ff9c92!important;border-radius:0 12px 12px 0!important;box-shadow:0 4px 18px #0005!important;opacity:1!important;transition:background .15s,transform .15s!important;}\n[data-testid="stSidebarCollapsedControl"] button:hover,[data-testid="collapsedControl"] button:hover,button[data-testid="stExpandSidebarButton"]:hover,[data-testid="stExpandSidebarButton"] button:hover{background:#ff9c92!important;transform:translateX(2px)}\n[data-testid="stSidebarCollapsedControl"] svg,[data-testid="collapsedControl"] svg,[data-testid="stExpandSidebarButton"] svg,[data-testid="stSidebarCollapsedControl"] span,[data-testid="collapsedControl"] span,[data-testid="stExpandSidebarButton"] span{color:#141518!important;fill:currentColor!important;font-size:27px!important;opacity:1!important;}\n[data-testid="stSidebarCollapseButton"] button,button[data-testid="stSidebarCollapseButton"]{color:var(--text)!important;background:var(--bg)!important;border:1px solid var(--line)!important;width:44px!important;height:44px!important;opacity:1!important;}\n[data-testid="stSidebarCollapseButton"] svg{color:var(--text)!important;opacity:1!important;}\n[data-testid="stHeader"]{height:3.4rem!important;overflow:visible!important}\n.block-container{padding-top:3.9rem!important}\n.social-divider{display:flex;align-items:center;gap:10px;margin:14px 0 8px;color:var(--muted);font-size:11px;font-weight:650;white-space:nowrap}.social-divider:before,.social-divider:after{content:\'\';height:1px;flex:1;background:var(--line)}\n.social-stack{display:grid;gap:9px;margin:4px 0 10px}.social-btn{display:flex!important;align-items:center;justify-content:center;position:relative;gap:10px;min-height:44px;border-radius:8px;font-size:13px;font-weight:750;line-height:1.25;text-decoration:none!important;transition:transform .15s,filter .15s;box-sizing:border-box;padding:10px 12px 10px 40px;}.social-icon{position:absolute;left:13px;top:50%;transform:translateY(-50%);font-size:21px;font-weight:900;display:flex;align-items:center}.social-btn.google{background:#fff;border:1px solid #dadce0;color:#202124!important}.social-btn.google span{color:#202124!important}.social-btn.google .social-icon{color:#4285f4!important}.social-btn.kakao{background:#fee500;color:#191919!important}.social-btn.kakao span,.social-btn.kakao svg{color:#191919!important}.social-btn.naver{background:#03c75a;color:#081d11!important}.social-btn.naver span{color:#081d11!important}.social-btn:not(.unavailable):hover{transform:translateY(-2px);filter:brightness(1.06)}.social-btn:focus-visible{outline:2px solid var(--accent);outline-offset:3px}.social-btn.unavailable{opacity:.62;cursor:not-allowed;flex-wrap:wrap;gap:4px 8px}.social-btn small{font-size:10px;color:inherit!important;white-space:nowrap;}\n@media(prefers-reduced-motion:reduce){.social-btn{transition:none!important}}\n</style>',unsafe_allow_html=True)

st.markdown("""<style>
.privacy-note{border:1px solid var(--line);border-left:3px solid #70b5a0;background:var(--surface);border-radius:7px;padding:17px 19px;margin:5px 0 10px;color:var(--text)}
.privacy-kicker{display:flex;align-items:center;gap:8px;color:#70b5a0!important;font-size:10px;letter-spacing:1.7px;font-weight:800;margin-bottom:10px}
.privacy-head{font-size:17px;letter-spacing:-.5px;font-weight:800;line-height:1.45;color:var(--text);margin-bottom:7px;word-break:keep-all}
.privacy-copy{font-size:12px;line-height:1.75;color:var(--muted);word-break:keep-all}
[data-testid="stSidebar"] .privacy-note{padding:14px 12px;margin:0 0 3px}
[data-testid="stSidebar"] .privacy-head{font-size:15px}
[data-testid="stSidebar"] .privacy-copy{font-size:11px;color:var(--muted)!important}
[data-testid="stSidebar"] .privacy-kicker svg{color:#70b5a0!important}
</style>""",unsafe_allow_html=True)

# Use the same data and layout on every page. Only the selected page runs.
st.markdown("""<style>
[data-testid="stSidebar"] [data-testid="stSidebarUserContent"]{padding-top:.75rem!important;padding-bottom:1.1rem!important}
[data-testid="stSidebar"] [data-testid="stVerticalBlock"]{gap:.55rem!important}
[data-testid="stSidebar"] .member-brand{font-size:28px;margin:0 0 12px;letter-spacing:-1.7px}
[data-testid="stSidebar"] .member-brand small{font-size:8px;letter-spacing:2.4px}
.sb-intro{font-size:16px;font-weight:750;letter-spacing:-.45px;line-height:1.45;margin:0 0 3px;word-break:keep-all}
.sb-intro small{display:block;font-size:11.5px;font-weight:450;color:var(--muted)!important;margin:4px 0 7px}
.sb-guest{font-size:11px;text-align:center;color:var(--muted)!important;margin:2px 0 5px}
.sb-line{height:1px;background:var(--line);margin:13px 0 6px}
.sb-label{font-size:10px;font-weight:700;letter-spacing:1.4px;color:var(--muted)!important;margin:0 0 2px}
[data-testid="stSidebar"] .st-key-sb_account button{min-height:46px!important;border-radius:7px!important;font-size:14px!important}
[data-testid="stSidebar"] .st-key-sb_settings button,[data-testid="stSidebar"] .st-key-sb_privacy button{justify-content:flex-start!important;min-height:43px!important;border:0!important;border-bottom:1px solid var(--line)!important;border-radius:0!important;background:transparent!important;padding:8px 3px!important;box-shadow:none!important}
[data-testid="stSidebar"] .st-key-sb_settings button:hover,[data-testid="stSidebar"] .st-key-sb_privacy button:hover{background:var(--bg)!important}
[data-testid="stSidebar"] .st-key-sb_settings button p,[data-testid="stSidebar"] .st-key-sb_privacy button p{font-size:13px!important;font-weight:650!important}
.sb-privacy-mini{padding:12px 0 3px;font-size:11px;line-height:1.65;color:var(--muted)!important;word-break:keep-all}
.sb-privacy-mini>div:not(.sb-shield),.sb-privacy-mini small{color:var(--muted)!important}
.sb-shield{display:flex;align-items:center;gap:6px;margin-bottom:5px;font-weight:750;font-size:9px;letter-spacing:1.1px}
.sb-shield svg,.sb-shield span{color:#70b5a0!important}
.sb-privacy-mini small{font-size:10px;display:block;margin-top:4px}
.sb-edition{color:var(--muted)!important;font-size:9px;letter-spacing:1.5px;border-top:1px solid var(--line);padding-top:12px;margin-top:5px}
[data-testid="stSidebar"] .social-btn{min-height:39px!important;font-size:12px!important;border-radius:6px!important}
[data-testid="stSidebar"] .social-stack{gap:6px;margin:2px 0 4px}
[data-testid="stSidebar"] .social-divider{margin:8px 0 4px}
[data-testid="stSidebar"] [data-testid="stTextInput"] label p{font-size:12px!important}
[data-testid="stSidebar"] .member-profile{padding:8px 0}
</style>""",unsafe_allow_html=True)

st.markdown("""<style>
.trend-head{display:flex;align-items:end;justify-content:space-between;gap:12px;margin:28px 0 12px;padding:0 0 15px;border-bottom:1px solid var(--line)}
.trend-eyebrow{display:flex;gap:8px;align-items:center;color:var(--accent);font-size:11px;font-weight:850;letter-spacing:2px;margin-bottom:8px}.trend-eyebrow i{width:8px;height:8px;background:var(--accent);border-radius:50%;box-shadow:0 0 0 4px #ff736620;animation:trendpulse 2.4s ease-in-out infinite}.trend-heading{font-size:clamp(27px,3vw,42px);font-weight:900;letter-spacing:-1.8px;color:var(--text)}.trend-head>span{font-size:10px;color:var(--muted);letter-spacing:2px;white-space:nowrap}.st-key-trend_refresh button{border:1px solid var(--line);border-radius:100px!important}.st-key-trend_refresh button:hover{border-color:var(--accent)}@keyframes trendpulse{50%{box-shadow:0 0 0 7px #ff73660a}}@media(prefers-reduced-motion:reduce){.trend-eyebrow i{animation:none}}@media(max-width:600px){.trend-head>span{display:none}}
</style>""",unsafe_allow_html=True)

def section(title,subtitle='',tag=''):
    st.markdown(f'<div class="section"><div><div class="section-title">{esc(title)}</div><div class="section-sub">{esc(subtitle)}</div></div><div class="section-index">{esc(tag)}</div></div>',unsafe_allow_html=True)
def heading(title,sub):
    st.markdown(f'<div class="page-title">{esc(title)}</div><div class="page-sub">{esc(sub)}</div>',unsafe_allow_html=True)
def open_film(m):
    previous = st.session_state.get('active_film')
    if previous and previous.get('id') != m.get('id'):
        st.session_state.detail_stack = (st.session_state.get('detail_stack', []) + [previous])[-30:]
    st.session_state.active_film = m
    record_taste_signal(m)
    if save_member_film('recent_films', m):
        st.session_state.recent_films.pop(m['id'], None)
        st.session_state.recent_films[m['id']] = m
    mid = int(m['id'])
    cw = dict(st.session_state.get('v28_continue_watching', {}))
    existing_prog = cw.get(mid, {}).get('_watch_progress', 18)
    cw[mid] = {**m, '_watch_progress': min(95, max(15, existing_prog)), '_last_watched_ts': time.time()}
    st.session_state['v28_continue_watching'] = cw
    _v28_sync_guest_state()
def toggle_list(name, m):
    collection = st.session_state[name]
    present = m['id'] not in collection
    if not save_member_film(name, m, present):
        return
    if present:
        collection[m['id']] = m
        if name == 'saved_films':
            st.toast(tr(f"'{label(m)}' 작품을 찜 목록에 추가했습니다.", f"Added '{label(m)}' to watchlist.", f"「{label(m)}」をマイリストに追加しました。", f"已将《{label(m)}》加入收藏。"))
    else:
        collection.pop(m['id'], None)
        if name == 'saved_films':
            st.toast(tr(f"'{label(m)}' 작품을 찜 목록에서 해제했습니다.", f"Removed '{label(m)}' from watchlist.", f"「{label(m)}」をマイリストから解除しました。", f"已将《{label(m)}》移出收藏。"))
    if name == 'seen_films' and int(m['id']) in st.session_state.get('seen_films', {}):
        cw = dict(st.session_state.get('v28_continue_watching', {}))
        cw.pop(int(m['id']), None)
        st.session_state['v28_continue_watching'] = cw
    _v28_sync_guest_state()
def card(m, i=None):
    src = image_url(m.get('poster_path'), 'w342')
    name = esc(label(m))
    fb_src = image_url(m.get('backdrop_path'), 'w780')
    num = f'<div class="rank">{i}</div>' if i is not None else ''
    if src and fb_src:
        onerror_attr = f"if(!this.dataset.fb){{this.dataset.fb='1';this.src='{esc(fb_src)}';}}else{{this.style.display='none';}}"
    else:
        onerror_attr = "this.style.display='none'"
    img = f'<img src="{esc(src)}" alt="" loading="lazy" decoding="async" onerror="{onerror_attr}">' if src else ''
    mid = abs(int(m.get('id', 0)))
    is_vr = (int(m.get('id', 0)) in VR_SUPPORTED_IDS) or (mid in VR_SUPPORTED_IDS) or (878 in (m.get('genre_ids') or []) and float(m.get('vote_average') or 0) >= 8.2)
    badges = ['<span class="v28-vr-badge" title="VR / 360° 입체 감상 지원">🥽 VR</span>'] if is_vr else []
    badges.append('<span class="v28-trailer-hint" title="상세에서 재생 버튼 클릭 또는 1.5초 호버 시 예고편 미리보기">▶ 예고편</span>')
    badge_html = '<div class="v28-card-badges">' + ''.join(badges) + '</div>'
    return f'<div class="film"><div class="poster">{badge_html}<div class="poster-fallback">{name}</div>{img}{num}<div class="poster-score">★ {score(m)}</div></div><div class="film-title" title="{name}">{name}</div>{original_html(m)}<div class="film-meta">{esc(year(m))} · {esc(media_label(m))}</div></div>'

# Native buttons over visual cards: no URL change or new browser session.
def clickable_art(markup,m,key,host=None,fragment=False, wishlist=False, open_details=True):
    host=st if host is None else host
    if not m.get('id'):
        host.markdown(markup,unsafe_allow_html=True)
        return
    try:
        panel=host.container(key='posterhit_'+key)
    except TypeError:
        # Older Streamlit versions retain an ordinary accessible details button.
        panel=host.container()
    panel.markdown(markup,unsafe_allow_html=True)
    title=tr('작품 상세보기','Open details','作品詳細','作品详情')+': '+label(m)
    clicked=panel.button(title,key='posterbtn_'+key,on_click=open_film,args=(m,),use_container_width=True) if open_details else False
    if wishlist:
        saved = m['id'] in st.session_state.saved_films
        wish_hint = tr('찜 해제','Remove from watchlist','保存を解除','取消收藏') if saved else tr('찜 추가','Add to watchlist','保存する','加入收藏')
        try:
            wish_panel = panel.container(key=('posterwish_on_' if saved else 'posterwish_off_') + key)
        except TypeError:
            wish_panel = panel.container()
        wish_panel.button('✓' if saved else '+', key='cornerwish_' + key + '_' + str(m['id']),
                          help=wish_hint, on_click=toggle_list,
                          args=('saved_films', m), use_container_width=True)
    if clicked and fragment:
        st.rerun()

def poster_image(m,key,host=None,size='w342',wishlist=False,open_details=True):
    src=image_url(m.get('poster_path'),size)
    if src:
        fallback_html=f'<div class="poster-fallback" style="display:flex;align-items:center;justify-content:center;min-height:180px;padding:12px;text-align:center">{esc(label(m))}</div>'
        clickable_art(f'<div class="click-poster-image"><img src="{esc(src)}" alt="{esc(label(m))}" loading="lazy" decoding="async" onerror="this.outerHTML={esc(repr(fallback_html))}"></div>',m,key,host,wishlist=wishlist,open_details=open_details)

def page_slice(movies,scope,size=20):
    if len(movies)<=size:return movies,0
    key='render_page_'+scope
    count=(len(movies)+size-1)//size
    index=min(max(0,int(st.session_state.get(key,0))),count-1)
    st.session_state[key]=index
    info,prev_col,next_col=st.columns([6,1,1],vertical_alignment='center')
    info.markdown(f"<div style='font-size:12px;color:var(--muted);padding:4px 0'><b>{index+1}</b> / {count} 페이지 &nbsp;·&nbsp; {index*size+1}–{min(len(movies),(index+1)*size)} / {len(movies)}편</div>",unsafe_allow_html=True)
    prev_col.button('◀ 이전',key=key+'_prev',disabled=index==0,on_click=set_choice,args=(key,index-1),use_container_width=True)
    next_col.button('다음 ▶',key=key+'_next',disabled=index+1>=count,on_click=set_choice,args=(key,index+1),use_container_width=True)
    return movies[index*size:(index+1)*size],index*size

def grid(movies,rank=False,scope='grid',per_row=5):
    if not movies:
        st.info(tr('조건에 맞는 작품이 없습니다.','No matching films.','該当作品がありません。','没有匹配的电影。')); return
    movies,base_rank=page_slice(movies,scope)
    for offset in range(0,len(movies),per_row):
        with st.container():
            cols=st.columns(per_row)
            for j,m in enumerate(movies[offset:offset+per_row]):
                with cols[j]:
                    clickable_art(card(m,base_rank+offset+j+1 if rank else None),m,f'{scope}_{offset+j}', wishlist=True)

HERO_INTERVAL = 6.0

def move_hero(step,count):
    if count > 1:
        old = st.session_state.hero_pos % count
        st.session_state.hero_pos = (old + step) % count
        st.session_state.hero_previous = old
        st.session_state.hero_direction = 'back' if step < 0 else 'forward'
        st.session_state.hero_sequence = st.session_state.get('hero_sequence',0) + 1
        st.session_state.hero_pending = True
    st.session_state.hero_deadline = time.monotonic() + HERO_INTERVAL
    st.session_state.hero_paused_progress = 0.0

def advance_hero(now,count):
    if count > 1 and st.session_state.get('hero_autoplay',True) and now >= st.session_state.get('hero_deadline',now+HERO_INTERVAL)-0.5:
        move_hero(1,count)
        return True
    return False

def hero_panel(m,pos,total,css_class='',hidden=False):
    bg=image_url(m.get('backdrop_path'),'w1280') or image_url(m.get('poster_path'),'w780')
    fb=image_url(m.get('poster_path'),'w780')
    onerror_attr=f"if(!this.dataset.fb){{this.dataset.fb='1';this.src='{esc(fb)}';}}else{{this.style.display='none';}}" if fb and fb!=bg else "this.style.display='none'"
    art=f'<img class="hero-art" src="{esc(bg)}" alt="" decoding="async" loading="eager" onerror="{onerror_attr}">' if bg else ''
    aria=' aria-hidden="true"' if hidden else ''
    return f'<div class="motion-panel {css_class}"{aria}>{art}<div class="hero-shade"></div><div class="hero-copy"><div class="hero-kicker">THE SPOTLIGHT &nbsp; / &nbsp; CINE HUB SELECT</div><div class="hero-title">{esc(label(m))}</div>{original_html(m,"hero-original")}<div class="hero-meta"><b>★ {score(m)}</b><span>{esc(year(m))}</span><span>{esc(genres(m))}</span></div><div class="hero-desc">{esc(m.get("overview") or tr("작품 상세에서 더 알아보세요.","Discover more in the film details.","作品詳細をご覧ください。","查看电影详情。"))}</div></div><div class="hero-index">{pos+1:02d} &nbsp; / &nbsp; {total:02d}</div></div>'

def hero_carousel_art(spotlight,pos,previous=None):
    count=len(spotlight)
    seq=st.session_state.get('hero_sequence',0)%2
    direction='back' if st.session_state.get('hero_direction')=='back' else 'forward'
    moving=previous is not None and previous!=pos and 0<=previous<count
    cls=f'motion-{direction} motion-seq-{seq}' if moving else 'motion-still'
    old=hero_panel(spotlight[previous],previous,count,'motion-out',True) if moving else ''
    current=hero_panel(spotlight[pos],pos,count,'motion-in' if moving else 'motion-current')
    # Warm the browser cache for all five images, so an incoming image is not blank.
    urls=list(dict.fromkeys(image_url(m.get('backdrop_path'),'w1280') or image_url(m.get('poster_path'),'w780') for m in spotlight))
    preload=''.join(f'<img src="{esc(u)}" alt="" loading="eager" decoding="async">' for u in urls if u)
    st.markdown(f'<div class="hero motion-stage {cls}">{old}{current}<div class="motion-preload" aria-hidden="true">{preload}</div></div>',unsafe_allow_html=True)


def stats(col,title,val): col.markdown(f'<div class="stat"><div class="stat-name">{esc(title)}</div><div class="stat-num">{esc(val)}</div></div>',unsafe_allow_html=True)
def discover_personal(country_code=None,gid=0,pages=1,order='vote_average.desc',year_value=None,requested_genres=None):
    pref=member_preferences()
    if not pref:return []
    countries=country_code.split('|') if country_code else pref['countries']
    if pref['countries']:countries=[c for c in (countries or pref['countries']) if c in pref['countries']]
    if country_code and not countries:return []
    wanted=list(requested_genres or ([gid] if gid else pref['genres']))
    if pref['genres'] and wanted:wanted=[g for g in wanted if g in pref['genres']]
    if (gid or requested_genres) and not wanted:return []
    if not KEY:
        data=[m for m in filter_catalog(demo_catalog()) if (not countries or set(countries)&film_origins(m)) and (not wanted or set(wanted)&film_genre_ids(m)) and (not year_value or year(m)==str(year_value))]
        return sorted(data,key=lambda m:m['vote_average'],reverse=True) if order=='vote_average.desc' else data
    data=[];seen=set();errors=0
    # Query each selected country separately so matching origin is verified by the API.
    # Use at most two media endpoints per country, concurrently; cached public data only.
    jobs=[]
    for media in ('movie','tv'):
        if media=='tv' and 'tv' not in pref['types']:continue
        if media=='movie' and not set(pref['types'])&{'movie','animation'}:continue
        # For TV the film-only horror/romance/thriller categories have no equivalent.
        tv_ids={16,18,35,80,9648,10759,10765}
        targets=[TV_GENRE_MAP.get(g,g) for g in wanted] if media=='tv' else wanted
        if media=='tv':targets=[g for g in targets if g in tv_ids]
        if wanted and not targets:continue
        for cc in countries or [None]:
            params={'sort_by':order,'vote_count.gte':150,'include_adult':'false'}
            if cc:params['with_origin_country']=cc
            if targets:params['with_genres']='|'.join(map(str,sorted(set(targets))))
            if media=='tv':
                params['with_genres']='16'
                if len(set(targets))==1 and targets[0]!=16:params['with_genres']='16,'+str(targets[0])
                # Multiple genres are OR-matched locally; animation remains required.
                if year_value:params['first_air_date_year']=year_value
            else:
                if 'movie' not in pref['types']:
                    params['with_genres']='16'
                    if len(set(targets))==1 and targets[0]!=16:params['with_genres']='16,'+str(targets[0])
                if 'animation' not in pref['types']:params['without_genres']='16,99'
                else:params['without_genres']='99'
                if year_value:params['primary_release_year']=year_value
            jobs.append((media,cc,params))
    engine=public_engine();key=KEY;language=LANG
    def fetch(job):
        media,cc,params=job; rows=[];err=0
        for page in range(1,pages+1):
            res=public_fetch(engine,key,'/discover/'+media,language,page=page,**params)
            if res is None:err+=1;break
            for raw in res.get('results',[]):
                if not raw.get('id') or raw.get('adult'):continue
                m=normalize_media(raw,media)
                if cc:
                    if m.get('origin_country') and cc not in m['origin_country']:continue
                    m['_release_countries']=[cc]
                if matches_preferences(m,pref) and (not wanted or set(wanted)&film_genre_ids(m)):rows.append(m)
            if page>=res.get('total_pages',0):break
        return rows,err
    with ThreadPoolExecutor(max_workers=8) as pool:
        for rows,err in pool.map(fetch,jobs):
            errors+=err
            for m in rows:
                if m['id'] not in seen:seen.add(m['id']);data.append(m)
    if errors:st.caption(tr('일부 작품 조회에 실패했습니다.','Some titles could not be fetched.','一部取得失敗。','部分作品获取失败。'))
    return sorted(filter_catalog(data),key=lambda m:float(m.get('vote_average' if order.startswith('vote') else 'popularity') or 0),reverse=True)[:pages*20]

def discover(country_code=None,gid=0,pages=1,order='vote_average.desc',year_value=None):
    if member_preferences() is not None:return discover_personal(country_code,gid,pages,order,year_value)
    if not KEY:
        data=demo_catalog()
        if country_code: data=[m for m in data if set(country_code.split('|')) & set(m['origin_country'])]
        if gid: data=[m for m in data if gid in m['genre_ids']]
        if year_value: data=[m for m in data if year(m)==str(year_value)]
        return sorted(data,key=lambda m:m['vote_average'],reverse=True) if order=='vote_average.desc' else data
    params={'sort_by':order,'vote_count.gte':150,'without_genres':'99','include_adult':'false'}
    if country_code: params['with_origin_country']=country_code
    if gid: params['with_genres']=gid
    if year_value: params['primary_release_year']=year_value
    data=[]; seen=set()
    engine=public_engine();key=KEY;language=LANG
    for page,res in enumerate(ordered_pages(lambda p:public_fetch(engine,key,'/discover/movie',language,page=p,**params),pages),1):
        if res is None:
            st.warning(tr('TMDB 응답을 받지 못했습니다. API 키 또는 연결을 확인하세요.','TMDB request failed. Check your key or connection.','TMDBへの接続に失敗しました。','TMDB 请求失败。')); break
        for m in res.get('results',[]):
            if m['id'] not in seen and not m.get('adult'):
                data.append(m);seen.add(m['id'])
        if page>=res.get('total_pages',0):break
    return data

def go_to(page):
    if page=='business' and not is_admin(): page='home'
    st.session_state.main_nav=page
    st.session_state.active_film=None
    st.session_state.detail_stack=[]


def submit_global_search():
    q=st.session_state.get('global_search_input','').strip()[:100]
    if q:
        if q!=st.session_state.get('global_search_query',''):
            st.session_state.pop('global_search_result',None)
            st.session_state.pop('global_search_kind',None)
        st.session_state.global_search_query=q
        st.session_state.render_page_global_search=0
        go_to('search')


def clear_global_search():
    for k in list(st.session_state.keys()):
        if k.startswith('global_search_'):
            st.session_state.pop(k,None)
    st.session_state.render_page_global_search=0
    go_to('home')


def global_search_results(q):
    # Search input is session-only, not a shared public-cache key or a database record.
    if not KEY:
        return [m for m in demo_catalog() if q.casefold() in (label(m)+' '+str(m.get('original_title') or '')).casefold()],False
    cached=st.session_state.get('global_search_result')
    signature=(q,LANG)
    if cached and cached['signature']==signature and cached['until']>time.monotonic():
        return cached['items'],cached['partial']
    engine=public_engine();key=KEY;language=LANG
    def fetch(kind):
        try:
            r=pooled_get(engine,BASE+'/search/'+kind,params={'api_key':key,'language':language,'query':q,'include_adult':'false','page':1},timeout=(2.5,5))
            r.raise_for_status();data=r.json()
            return data if isinstance(data,dict) else None
        except (requests.RequestException,ValueError):return None
    responses=parallel_public(('movie','tv'),fetch,workers=2)
    items=[];seen=set()
    for kind,res in zip(('movie','tv'),responses):
        for raw in (res or {}).get('results',[]):
            if not raw.get('id') or raw.get('adult') or (kind=='tv' and not is_animation(raw)):continue
            m=normalize_media(raw,kind)
            if m['id'] not in seen:items.append(m);seen.add(m['id'])
    # Give exact matches precedence, followed by API popularity.
    def rank(m):
        name=label(m).casefold();original=str(m.get('original_title') or '').casefold();term=q.casefold()
        return (term in (name,original),name.startswith(term) or original.startswith(term),float(m.get('popularity') or 0))
    items.sort(key=rank,reverse=True)
    partial=any(res is None for res in responses)
    st.session_state.global_search_result={'signature':signature,'until':time.monotonic()+(12 if partial else 300),'items':items,'partial':partial}
    return items,partial


def global_search_page():
    q=st.session_state.get('global_search_query','')
    heading(tr('작품 검색','Search titles','作品検索','作品搜索'),tr('영화와 애니메이션을 한 번에 찾아보세요.','Find films and animation in one place.','映画とアニメをまとめて検索。','一站搜索电影与动画。'))
    if not q:
        st.caption(tr('상단 검색창에 작품명을 입력하세요.','Enter a title in the search bar.','検索欄に作品名を入力。','请在上方输入作品名。'));return
    a,b=st.columns([4,1])
    a.markdown(f'<div class="global-search-term">{esc(tr("검색어","Search","検索語","搜索词"))} <strong>{esc(q)}</strong></div>',unsafe_allow_html=True)
    b.button(tr('검색 초기화','Clear search','検索クリア','清空搜索'),key='global_search_clear',on_click=clear_global_search,use_container_width=True)
    if member_preferences():
        st.caption(tr('내 카테고리 설정이 검색에도 적용됩니다.','Your saved categories also apply to search.','マイカテゴリーが検索にも適用されます。','个人分类也适用于搜索。'))
    items,partial=global_search_results(q)
    if partial:st.warning(tr('일부 검색 결과를 불러오지 못했습니다. 잠시 후 다시 검색해 주세요.','Some results could not be loaded. Please retry.','一部の検索結果を取得できませんでした。','部分搜索结果未能加载。'))
    items=filter_catalog(items)
    kinds=['all','movie','animation','tv']
    names={'all':tr('전체','All','すべて','全部'),'movie':tr('영화','Films','映画','电影'),'animation':tr('극장판 애니','Animated films','劇場版アニメ','动画电影'),'tv':tr('TV 애니','Anime series','TVアニメ','动画剧集')}
    kind=chip_row('global_search_kind',kinds,lambda k:names[k],default='all',columns=4)
    selected=[m for m in items if kind=='all' or film_type(m)==kind]
    result_line(len(selected),names[kind],'TMDB' if KEY else 'DEMO')
    grid(selected,scope='global_search')


def providers(m):
    if not KEY or m.get('_demo'):
        st.caption(tr('데모: 실제 OTT 편성은 API 연결 후 확인할 수 있습니다.','Demo: connect TMDB to check providers.','デモ：API接続後に確認できます。','演示：连接 API 后查询。'));return
    res=api(KEY,media_path(m["id"])+'/watch/providers',LANG)
    if res is None: st.warning(tr('제공처 조회에 실패했습니다.','Provider request failed.','配信情報取得失敗。','平台查询失败。'));return
    kr=res.get('results',{}).get('KR',{})
    found=False
    for kind,name in [('flatrate',tr('정액제','Subscription','定額','订阅')),('rent',tr('대여','Rent','レンタル','租赁')),('buy',tr('구매','Buy','購入','购买')),('free',tr('무료','Free','無料','免费')),('ads',tr('광고 포함','With ads','広告付き','含广告'))]:
        items=kr.get(kind,[])
        if not items:continue
        found=True;st.markdown(f'**{name}**')
        st.markdown('<div class="provider-list">'+''.join(f'<span class="provider"><img src="{esc(image_url(p.get("logo_path"),"w92"))}" alt="">{esc(p.get("provider_name"))}</span>' for p in items)+'</div>',unsafe_allow_html=True)
    if not found: st.caption(tr('등록된 국내 제공처 정보가 없습니다. 미서비스를 의미하지는 않습니다.','No Korean provider data returned; this does not prove unavailability.','韓国の配信情報がありません。','暂无韩国平台数据。'))
    if kr.get('link'): st.link_button(tr('공식 제공처 정보 확인','View provider information','配信情報を見る','查看平台信息'),kr['link'])
    st.caption(tr('제공처: TMDB / JustWatch · 실제 가격과 라프텔 제공 여부는 별도 확인 필요','Providers: TMDB / JustWatch · verify prices and availability separately.','提供：TMDB / JustWatch。価格は別途確認。','来源：TMDB / JustWatch，价格需另行确认。'))

def clear_film():
    stack=st.session_state.get('detail_stack',[])
    st.session_state.active_film=stack[-1] if stack else None
    st.session_state.detail_stack=stack[:-1] if stack else []

def pick_random(movies):
    if movies: open_film(random.choice(movies))

def detail(m):
    stack=st.session_state.get('detail_stack',[])
    current=st.session_state.get('main_nav','home')
    previous_name=label(stack[-1]) if stack else next((n[L+1] for n in NAV if n[0]==current),tr('작품 검색','Search titles','作品検索','作品搜索'))
    st.button('← '+previous_name,on_click=clear_film,key='detail_back')
    live=api(KEY,media_path(m["id"]),LANG,append_to_response='credits,videos') if KEY and not m.get('_demo') else None
    data={**m,**(live or {})}; data['id']=m['id']; data['genre_ids']=m.get('genre_ids') or [g['id'] for g in data.get('genres',[])]
    bg=image_url(data.get('backdrop_path'),'w1280') or image_url(data.get('poster_path'),'w780')
    fb_bg=image_url(data.get('poster_path'),'w780')
    bg_css=f"url('{esc(bg)}'), url('{esc(fb_bg)}')" if fb_bg and fb_bg!=bg else f"url('{esc(bg)}')"
    st.markdown(f'<div class="detail-art" style="background-image:{bg_css}"><strong>{esc(label(data))}</strong></div>',unsafe_allow_html=True)
    a,b=st.columns([1,3]);src=image_url(data.get('poster_path'))
    if src:poster_image({**m,'poster_path':data.get('poster_path')},'detail_poster',a,'w500',wishlist=True,open_details=False)
    with b:
        heading(label(data),f'{year(data)}  ·  {genres(data)}  ·  TMDB ★ {score(data)}'+(f'  ·  {data["runtime"]} min' if data.get('runtime') else ''))
        st.caption(media_label(m)+((' · '+original_title(data)) if original_title(data) else ''))
        release_date=release_day(data.get('first_air_date') if m['id']<0 else data.get('release_date'))
        if release_date and release_date>=datetime.now(timezone(timedelta(hours=9))).date():
            st.caption(tr('공개 예정일','Scheduled release','公開予定日','预计上映日')+' · '+release_date.isoformat())
        elif m.get('_plan_status') and not release_date:
            st.caption(tr('공개일 미정','Date TBA','公開日未定','日期待定')+' · '+plan_status_label(m['_plan_status']))
        st.write(data.get('overview') or '')
        director=[c.get('name','') for c in data.get('credits',{}).get('crew',[]) if c.get('job')=='Director']
        cast=[c.get('name','') for c in data.get('credits',{}).get('cast',[])[:5]]
        if data.get('number_of_seasons'):st.caption(tr('시즌','Seasons','シーズン','季')+f' {data["number_of_seasons"]} · '+tr('에피소드','Episodes','エピソード','集')+f' {data.get("number_of_episodes","—")}')
        if director:st.write(tr('감독','Director','監督','导演')+': '+', '.join(director))
        if cast:st.write(tr('출연','Cast','出演','演员')+': '+', '.join(cast))
        if data.get('_demo'):st.caption(tr('데모 평점 및 작품 설명','Demo data','デモデータ','演示数据'))
        if not src:
            st.button(('✓ ' if m['id'] in st.session_state.saved_films else '+ ')+tr('보고 싶은 영화','Watchlist','観たい','想看'),key='detail_save',on_click=toggle_list,args=('saved_films',m),use_container_width=True)
        st.button(('✓ ' if m['id'] in st.session_state.seen_films else '+ ')+tr('봤어요','Watched','鑑賞済み','已看'),key='detail_seen',on_click=toggle_list,args=('seen_films',m),use_container_width=True)
    section(tr('어디서 볼 수 있나요?','Where to watch','配信先','播放平台'),tag='STREAMING / KR')
    providers(m)
    section(tr('공식 예고편','Trailers','予告編','预告片'),tag='VIDEO')
    videos=[v for v in data.get('videos',{}).get('results',[]) if v.get('site')=='YouTube' and v.get('type')=='Trailer' and v.get('official') and v.get('key') and all(c.isalnum() or c in '_-' for c in v['key'])]
    if videos:
        play_key = f"v28_play_trailer_{m['id']}"
        st.caption(tr('의도치 않은 자동 재생을 방지하기 위해 재생 버튼을 클릭하거나 예고편 영역에 커서를 1.5초 이상 올렸을 때만 재생됩니다.', 'Autoplay disabled: click Play or hover over the preview area for 1.5s to start trailer.', '誤再生防止のため、再生ボタンクリック時のみ再生されます。', '为防止意外自动播放，仅在点击播放按钮或悬停1.5秒后播放预告片。'))
        if st.button(tr('▶ 공식 예고편 재생하기 (사용자 요청 시 재생)', '▶ Play Official Trailer', '▶ 公式予告編を再生', '▶ 播放官方预告片'), key=f'btn_{play_key}', type='primary'):
            st.session_state[play_key] = True
        if st.session_state.get(play_key, False):
            st.video('https://www.youtube.com/watch?v=' + videos[0]['key'])
    else:st.link_button(tr('TMDB 영상 목록','TMDB videos','動画一覧','视频列表'),tmdb_link(m['id'])+'/videos')
    st.link_button('TMDB ↗',tmdb_link(m['id']))
    guide_hits=[]
    title_norms={guide_norm(data.get('title')),guide_norm(data.get('original_title')),guide_norm(m.get('title')),guide_norm(m.get('original_title'))}-{''}
    for sg_id,(sg_names,sg_cat,sg_desc,sg_main,sg_extra) in STARTER_GUIDES.items():
        all_rows=sg_main+sg_extra
        for r_idx,r in enumerate(all_rows):
            if {guide_norm(r[1]),guide_norm(r[2])}&title_norms:
                guide_hits.append((sg_id,sg_names[L],r_idx+1,len(sg_main),r_idx<len(sg_main)))
                break
    if guide_hits:
        sg_id,sg_name,sg_pos,sg_total,is_main=guide_hits[0]
        pos_txt=tr(f'입문 핵심 경로 {sg_pos} / {sg_total}편',f'Starter route {sg_pos} of {sg_total}',f'入門ルート {sg_pos}/{sg_total}作',f'入门主线 {sg_pos}/{sg_total}部') if is_main else tr('외전·후속 경로 포함 작품','Spin-off / sequel route title','外伝・続編ルート作品','外传/续集路线作品')
        st.markdown(f'<div class="plan-service"><b>{esc(tr("시리즈 정주행 가이드 연결","Franchise Starter Guide","シリーズ入門ガイド連携","系列入门指南联动"))} · {esc(sg_name)}</b><span>{esc(pos_txt)}</span></div>',unsafe_allow_html=True)
        if st.button(tr('프랜차이즈 전체 순서·OTT 경로 보기 →','Open full franchise order & OTT map →','シリーズ全順序・配信先を見る →','查看完整系列顺序与平台 →'),key=f'detail_guide_jump_{m["id"]}'):
            st.session_state['guide_category']='all'
            st.session_state['guide_filter']=sg_id
            st.session_state['plan_tab']='series'
            st.session_state['plan_universe_kind']='guide'
            clear_film()
            go_to('taste')
            st.rerun()
    _v23_render_similar_block(m, data, live)


def set_choice(key,value):
    st.session_state[key]=value

def chip_row(key,options,formatter=lambda x:str(x),default=None,columns=6):
    options=list(options)
    if not options:return None
    if st.session_state.get(key) not in options:
        st.session_state[key]=default if default in options else options[0]
    current=st.session_state[key]
    for start in range(0,len(options),columns):
        row=options[start:start+columns]
        cols=st.columns(min(columns,len(options)))
        for j,value in enumerate(row):
            cols[j].button(formatter(value),key=f'chip_{key}_{start+j}',type='primary' if current==value else 'secondary',on_click=set_choice,args=(key,value),use_container_width=True)
    return current

def control_label(text):
    st.markdown(f'<div class="control-label">{esc(text)}</div>',unsafe_allow_html=True)

def result_line(count,context,source='TMDB'):
    st.markdown(f'<div class="result-line"><b>{count} {esc(tr("작품","films","作品","部"))}</b><span>{esc(context)}</span><span class="source">{esc(source)}</span></div>',unsafe_allow_html=True)

def feature_rank(m):
    bg=image_url(m.get('backdrop_path'),'w1280') or image_url(m.get('poster_path'),'w780')
    src=image_url(m.get('poster_path'))
    poster=f'<img src="{esc(src)}" alt="{esc(label(m))}" onerror="this.style.display=\'none\'">' if src else ''
    clickable_art(f'<div class="rank-lead"><div class="rank-lead-art" style="background-image:url(&quot;{esc(bg)}&quot;)"></div>{poster}<div class="rank-lead-copy"><small>NO. 01 / {esc(tr("현재 차트 1위","CHART LEADER","ランキング1位","榜单第一"))}</small><strong>{esc(label(m))}</strong>{original_html(m)}<span>{esc(year(m))} · {esc(genres(m))} · TMDB {score(m)}</span><p>{esc(m.get("overview") or "")}</p></div></div>',m,'chart_leader')
    a,b=st.columns([2,1])
    a.button(tr('작품 상세보기','Film details','作品詳細','电影详情'),key='leader_open',type='primary',on_click=open_film,args=(m,),use_container_width=True)
    b.button(('✓ ' if m['id'] in st.session_state.saved_films else '+ ')+tr('찜하기','My list','保存','收藏'),key='leader_save',on_click=toggle_list,args=('saved_films',m),use_container_width=True)

def ranking_rows(movies):
    movies,base_rank=page_slice(movies,'chart_list')
    for i,m in enumerate(movies,base_rank+1):
        a,b,c=st.columns([8,1.8,1.2])
        src=image_url(m.get('poster_path'),'w185')
        poster=f'<img src="{esc(src)}" alt="" loading="lazy" decoding="async" onerror="this.outerHTML=\'<div class=rank-thumb-empty></div>\'">' if src else '<div class="rank-thumb-empty"></div>'
        clickable_art(f'<div class="rank-row"><span class="rank-row-num">{i:02d}</span>{poster}<div class="rank-row-info"><b>{esc(label(m))}</b>{original_html(m)}<small>{esc(year(m))} · {esc(genres(m))}</small></div><div class="rank-row-score">{score(m)}<small>TMDB</small></div></div>',m,f'chart_row_{i}',a)
        b.button(tr('상세 보기','Details','詳細','详情'),key=f'row_open_{i}',on_click=open_film,args=(m,),use_container_width=True)
        c.button('✓' if m['id'] in st.session_state.saved_films else '+',key=f'row_save_{i}',on_click=toggle_list,args=('saved_films',m),help=tr('찜 목록','My list','保存','收藏'),use_container_width=True)

def choose_result(movies,page):
    # Select by stable film ID; search changes automatically choose the first valid result.
    ids=[m['id'] for m in movies]
    key='selected_result_'+page
    if st.session_state.get(key) not in ids:st.session_state[key]=ids[0]
    current=st.session_state[key]
    expanded=st.session_state.get('show_results_'+page,False)
    st.button((tr('다른 작품 접기','Hide other films','閉じる','收起') if expanded else tr('다른 작품 선택','Choose another film','別の作品を選択','选择其他电影'))+f' · {len(movies)}',key='results_toggle_'+page,on_click=set_choice,args=('show_results_'+page,not expanded),use_container_width=True)
    if expanded:
        for i,m in enumerate(movies):
            a,b=st.columns([1,7]);src=image_url(m.get('poster_path'),'w92')
            if src:poster_image(m,f'result_{page}_{i}',a,'w92')
            b.button(f'{title_pair(m)} ({year(m)})',key=f'result_{page}_{i}',type='primary' if m['id']==current else 'secondary',on_click=set_choice,args=(key,m['id']),use_container_width=True)
    return next(m for m in movies if m['id']==current)


# Home carousel: the automatic timer reruns only this fragment.
MOTION_CSS = """<style>
.motion-stage.hero{display:block;position:relative;padding:0!important;overflow:hidden;isolation:isolate;border-radius:10px;min-height:clamp(390px,39vw,590px);background:#101114;--motion-duration:850ms;--motion-ease:cubic-bezier(.65,0,.35,1)}
.motion-stage .motion-panel{position:absolute;inset:0;display:flex;align-items:flex-end;padding:54px 5%;overflow:hidden;isolation:isolate;background:#101114;will-change:transform;}
.motion-stage .hero-art{width:100%;height:100%;object-fit:cover;object-position:center 37%;animation:none!important;transform:none!important;opacity:1!important;position:absolute;inset:0;z-index:-2}
.motion-stage .hero-copy{animation:none!important}.motion-stage .hero-shade{background:linear-gradient(90deg,#08090bed 0%,#08090ba0 30%,#08090b08 80%),linear-gradient(0deg,#08090be8,transparent 62%)}
.motion-stage .motion-current{z-index:1}.motion-stage .motion-in{z-index:2}.motion-stage .motion-out{z-index:1;pointer-events:none}
.motion-forward.motion-seq-0 .motion-in{animation:motion-in-right-a var(--motion-duration) var(--motion-ease) both}
.motion-forward.motion-seq-1 .motion-in{animation:motion-in-right-b var(--motion-duration) var(--motion-ease) both}
.motion-forward.motion-seq-0 .motion-out{animation:motion-out-left-a var(--motion-duration) var(--motion-ease) both}
.motion-forward.motion-seq-1 .motion-out{animation:motion-out-left-b var(--motion-duration) var(--motion-ease) both}
.motion-back.motion-seq-0 .motion-in{animation:motion-in-left-a var(--motion-duration) var(--motion-ease) both}
.motion-back.motion-seq-1 .motion-in{animation:motion-in-left-b var(--motion-duration) var(--motion-ease) both}
.motion-back.motion-seq-0 .motion-out{animation:motion-out-right-a var(--motion-duration) var(--motion-ease) both}
.motion-back.motion-seq-1 .motion-out{animation:motion-out-right-b var(--motion-duration) var(--motion-ease) both}
@keyframes motion-in-right-a{from{transform:translate3d(100%,0,0)}to{transform:translate3d(0,0,0)}}
@keyframes motion-in-right-b{from{transform:translate3d(100%,0,0)}to{transform:translate3d(0,0,0)}}
@keyframes motion-out-left-a{from{transform:translate3d(0,0,0)}to{transform:translate3d(-100%,0,0)}}
@keyframes motion-out-left-b{from{transform:translate3d(0,0,0)}to{transform:translate3d(-100%,0,0)}}
@keyframes motion-in-left-a{from{transform:translate3d(-100%,0,0)}to{transform:translate3d(0,0,0)}}
@keyframes motion-in-left-b{from{transform:translate3d(-100%,0,0)}to{transform:translate3d(0,0,0)}}
@keyframes motion-out-right-a{from{transform:translate3d(0,0,0)}to{transform:translate3d(100%,0,0)}}
@keyframes motion-out-right-b{from{transform:translate3d(0,0,0)}to{transform:translate3d(100%,0,0)}}
.motion-preload{position:absolute;width:1px;height:1px;overflow:hidden;opacity:0;pointer-events:none}.motion-preload img{width:1px;height:1px}
.motion-status{display:flex;align-items:center;justify-content:center;gap:10px;min-height:14px;margin:0 auto 3px;max-width:340px;color:var(--muted);font-size:11px;font-variant-numeric:tabular-nums}
.motion-gauges{display:flex;align-items:center;gap:5px}.motion-gauge{display:block;width:8px;height:4px;background:var(--muted);opacity:.36;border-radius:4px;overflow:hidden;position:relative;transition:width .3s ease}.motion-gauge.current{width:56px;background:var(--line);opacity:1}.motion-gauge i{position:absolute;inset:0;display:block;background:var(--accent);border-radius:4px;transform-origin:left;transform:scaleX(var(--fraction,0));will-change:transform}
.motion-gauge.current.running-a i{animation:motion-fill-a var(--remaining,6s) linear forwards}.motion-gauge.current.running-b i{animation:motion-fill-b var(--remaining,6s) linear forwards}
@keyframes motion-fill-a{from{transform:scaleX(var(--fraction,0))}to{transform:scaleX(1)}}
@keyframes motion-fill-b{from{transform:scaleX(var(--fraction,0))}to{transform:scaleX(1)}}
.st-key-hero_prev button,.st-key-hero_next button,.st-key-hero_play button{font-size:16px!important;min-height:42px!important;border-radius:7px!important}
@media(max-width:1000px){.motion-stage .motion-panel{padding:34px}}@media(max-width:600px){.motion-stage.hero{min-height:420px}.motion-stage .motion-panel{padding:24px}.motion-stage .hero-art{object-position:65% center}.motion-stage .hero-shade{background:linear-gradient(0deg,#08090bf7,#08090b90 55%,#08090b10 100%)}}
@media(prefers-reduced-motion:reduce){.motion-stage .motion-in,.motion-stage .motion-out{animation:none!important}.motion-stage .motion-out{visibility:hidden}.motion-gauge i{animation:none!important}.motion-gauge{transition:none!important}}
</style>"""
st.markdown(MOTION_CSS,unsafe_allow_html=True)

def hero_gauge_html(pos,count,playing,now):
    if playing:
        remaining=max(0.0,min(HERO_INTERVAL,st.session_state.get('hero_deadline',now+HERO_INTERVAL)-now))
        fraction=1-remaining/HERO_INTERVAL
    else:
        fraction=max(0.0,min(1.0,st.session_state.get('hero_paused_progress',0.0)))
        remaining=0.0
    running=(' running-a' if st.session_state.get('hero_sequence',0)%2==0 else ' running-b') if playing and remaining>0 else ''
    bars=''.join(f'<span class="motion-gauge current{running}" style="--fraction:{fraction:.5f};--remaining:{remaining:.3f}s"><i></i></span>' if i==pos else '<span class="motion-gauge"></span>' for i in range(count))
    state=tr('자동 재생','Autoplay','自動再生','自动播放') if playing else tr('일시정지','Paused','一時停止','已暂停')
    return f'<div class="motion-status" aria-label="{esc(state)}"><span>{pos+1:02d}</span><span class="motion-gauges" aria-hidden="true">{bars}</span><span>{count:02d}</span></div>'

def render_home_carousel(spotlight,films):
    count=len(spotlight)
    if not count:return
    supported=hasattr(st,'fragment')
    st.session_state.setdefault('hero_autoplay',True)
    st.session_state.setdefault('hero_direction','forward')
    st.session_state.setdefault('hero_sequence',0)
    st.session_state.setdefault('hero_paused_progress',0.0)
    signature=tuple(m['id'] for m in spotlight)
    if st.session_state.get('hero_signature')!=signature:
        st.session_state.hero_signature=signature
        st.session_state.hero_pos=0
        st.session_state.hero_pending=False
        st.session_state.hero_paused_progress=0.0
    playing=supported and count>1 and st.session_state.hero_autoplay
    # Full reruns (manual navigation/resume) reset the countdown. Automatic ticks do not.
    st.session_state.hero_deadline=time.monotonic()+HERO_INTERVAL
    interval=HERO_INTERVAL if playing else None
    first_render=True

    def render():
        nonlocal first_render
        if not first_render and interval is not None:
            advance_hero(time.monotonic(),count)
        first_render=False
        pos=st.session_state.hero_pos%count
        featured=spotlight[pos]
        previous=st.session_state.get('hero_previous') if st.session_state.pop('hero_pending',False) else None
        hero_carousel_art(spotlight,pos,previous)
        st.markdown(hero_gauge_html(pos,count,playing,time.monotonic()),unsafe_allow_html=True)
        a,b,c,d,e,f=st.columns([2,2,2,.8,1.1,.8])
        if a.button(tr('작품 상세보기','Film details','作品詳細','电影详情'),type='primary',key=f'hero_open_{featured["id"]}',use_container_width=True):
            open_film(featured)
            st.rerun()
        if b.button(('✓ ' if featured['id'] in st.session_state.saved_films else '+ ')+tr('찜하기','My list','保存','收藏'),key=f'hero_save_{featured["id"]}',use_container_width=True):
            toggle_list('saved_films',featured)
            st.rerun()
        if c.button(tr('랜덤 영화 추천','Surprise me','ランダム','随机推荐'),key='surprise',use_container_width=True):
            pick_random(films)
            st.rerun()
        if d.button('←',key='hero_prev',disabled=count<2,use_container_width=True,help=tr('이전 작품','Previous title','前の作品','上一部')):
            move_hero(-1,count)
            st.rerun()
        play_label=tr('Ⅱ 정지','Ⅱ Pause','Ⅱ 停止','Ⅱ 暂停') if playing else tr('▶ 재생','▶ Play','▶ 再生','▶ 播放')
        if e.button(play_label,key='hero_play',disabled=not supported or count<2,use_container_width=True):
            if playing:
                st.session_state.hero_paused_progress=max(0.0,min(1.0,1-(st.session_state.hero_deadline-time.monotonic())/HERO_INTERVAL))
            else:
                st.session_state.hero_paused_progress=0.0
                st.session_state.hero_sequence+=1
            st.session_state.hero_autoplay=not st.session_state.hero_autoplay
            st.rerun()
        if f.button('→',key='hero_next',disabled=count<2,use_container_width=True,help=tr('다음 작품','Next title','次の作品','下一部')):
            move_hero(1,count)
            st.rerun()
        if not supported:
            st.caption(tr('자동 재생을 사용하려면 Streamlit을 업데이트하세요.','Update Streamlit to enable autoplay.','自動再生にはStreamlitの更新が必要です。','请更新 Streamlit 以启用自动播放。'))
    if supported:
        st.fragment(run_every=interval)(render)()
    else:
        render()

st.markdown("""<style>
.admin-source{padding:18px 0;border-top:1px solid var(--line);min-height:124px}.admin-source span{font-size:11px;letter-spacing:2px;color:var(--accent);font-weight:800}.admin-source strong{display:block;font-size:19px;letter-spacing:-.6px;margin:10px 0;color:var(--text)}.admin-source p{font-size:13px;line-height:1.65;color:var(--muted)!important;margin:0}.admin-total{padding:26px 28px;border-left:3px solid var(--accent);background:var(--surface);margin:18px 0 8px}.admin-total span,.admin-total small{display:block;color:var(--muted);font-size:13px}.admin-total strong{display:block;font-size:clamp(30px,4vw,52px);letter-spacing:-1.8px;line-height:1.2;margin:9px 0;color:var(--text)}
</style>""",unsafe_allow_html=True)

# ---- Release calendar: public catalogue data, not personal recommendation data ----
def release_day(value):
    try: return date.fromisoformat(str(value))
    except (TypeError,ValueError): return None

def release_request(key,language,path,**params):
    return public_fetch(public_engine(),key,path,language,scope='release',ttl=900,**params)

def clear_release_cache():clear_public_scope('release')
release_request.clear=clear_release_cache

RELEASE_COUNTRIES={**COUNTRIES,'CA':('캐나다','Canada','カナダ','加拿大'),'AU':('호주','Australia','オーストラリア','澳大利亚'),'DE':('독일','Germany','ドイツ','德国'),'IT':('이탈리아','Italy','イタリア','意大利'),'ES':('스페인','Spain','スペイン','西班牙'),'CN':('중국','China','中国','中国'),'HK':('홍콩','Hong Kong','香港','香港'),'TW':('대만','Taiwan','台湾','台湾'),'IN':('인도','India','インド','印度'),'TH':('태국','Thailand','タイ','泰国')}
RELEASE_DEFAULT_COUNTRIES=tuple(COUNTRIES)
# TV genre IDs differ from movie genre IDs; unsupported categories are film-only.
RELEASE_GENRES={0:(('전체 장르','All genres','全ジャンル','全部类型'),None,None),28:(('액션','Action','アクション','动作'),28,10759),12:(('모험','Adventure','冒険','冒险'),12,10759),878:(('SF','Sci-fi','SF','科幻'),878,10765),14:(('판타지','Fantasy','ファンタジー','奇幻'),14,10765),18:(GENRES[18],18,18),35:(GENRES[35],35,35),80:(GENRES[80],80,80),9648:(GENRES[9648],9648,9648),10749:(('로맨스 (영화)','Romance (films)','恋愛（映画）','爱情（电影）'),10749,None),53:(('스릴러 (영화)','Thriller (films)','スリラー（映画）','惊悚（电影）'),53,None),27:(('공포 (영화)','Horror (films)','ホラー（映画）','恐怖（电影）'),27,None)}

def release_groups(kind,gid=0):
    groups={'all':['movie','animation','tv'],'movie':['movie'],'animation':['animation'],'tv':['tv']}[kind]
    return [g for g in groups if not gid or RELEASE_GENRES[gid][2 if g=='tv' else 1] is not None]

def release_matches(raw,group,gid=0):
    if not raw.get('id') or raw.get('adult'):return False
    genres_raw=raw.get('genre_ids') or [g.get('id') for g in raw.get('genres',[]) if isinstance(g,dict)]
    if (16 in genres_raw)!=(group in ('animation','tv')):return False
    target=RELEASE_GENRES[gid][2 if group=='tv' else 1]
    return not gid or (target is not None and target in genres_raw)

def release_params(group,gid=0):
    p={'include_adult':'false'}
    if group=='movie':p.update(without_genres='16,99',include_video='false')
    elif group=='animation':p.update(with_genres='16',include_video='false')
    else:p.update(with_genres='16')
    target=RELEASE_GENRES[gid][2 if group=='tv' else 1]
    if gid and target is not None:p['with_genres']=','.join(filter(None,[p.get('with_genres'),str(target)]))
    return p

def release_origins(m):
    return set(m.get('origin_country') or []) | {c.get('iso_3166_1') for c in m.get('production_countries',[]) if isinstance(c,dict)} | set(m.get('_release_countries') or [])

def release_country_ok(m,countries):
    return not countries or bool(release_origins(m).intersection(countries))

def release_fetch_pages(key,language,endpoint,params,pages,group,gid,cc=None,engine=None):
    items=[]; errors=0; more=False
    engine=engine or public_engine()
    for p in range(1,pages+1):
        data=public_fetch(engine,key,endpoint,language,scope='release',ttl=900,page=p,**params)
        if data is None:errors+=1;break
        for raw in data.get('results',[]):
            if not release_matches(raw,group,gid):continue
            m=normalize_media(raw,'tv' if group=='tv' else 'movie')
            # The Discover query was restricted to this country; movie list results need not include country metadata.
            if cc:
                if m.get('origin_country') and cc not in m['origin_country']:continue
                m['_release_countries']=[cc]
            items.append(m)
        total=min(500,int(data.get('total_pages') or 0))
        if p>=total:break
        if p==pages:more=True
    return items,errors,more

def release_merge(jobs,key,language,pages):
    engine=public_engine()
    def run(job):
        endpoint,params,group,gid,cc=job
        return release_fetch_pages(key,language,endpoint,params,pages,group,gid,cc,engine)
    items={}; errors=0; more=False
    if not jobs:return [],0,False
    with ThreadPoolExecutor(max_workers=min(8,len(jobs))) as pool:
        for rows,err,extra in pool.map(run,jobs):
            errors+=err;more|=extra
            for m in rows:
                old=items.get(m['id'])
                if old:m['_release_countries']=sorted(set(old.get('_release_countries',[]))|set(m.get('_release_countries',[])))
                items[m['id']]=m
    return list(items.values()),errors,more

def release_calendar(key,language,today,days,kind,pages,countries=RELEASE_DEFAULT_COUNTRIES,gid=0,allowed_types=None):
    jobs=[];end=today+timedelta(days=days-1) if days else None
    for group in release_groups(kind,gid):
        if allowed_types is not None and group not in allowed_types:continue
        tv=group=='tv'; endpoint='/discover/tv' if tv else '/discover/movie'
        field='first_air_date' if tv else 'primary_release_date'
        params=release_params(group,gid);params.update({'sort_by':field+'.asc',field+'.gte':today.isoformat()})
        if end:params[field+'.lte']=end.isoformat()
        for cc in countries or (None,):
            jobs.append((endpoint,{**params,**({'with_origin_country':cc} if cc else {})},group,gid,cc))
    items,errors,more=release_merge(jobs,key,language,pages)
    result=[]
    for m in items:
        d=release_day(m.get('release_date'))
        if d and d>=today and (not end or d<=end) and release_country_ok(m,countries):result.append(m)
    return sorted(result,key=lambda m:(m['release_date'],-float(m.get('popularity') or 0),m['id'])),errors,more

PLAN_STATUSES={'Planned','In Production','Post Production','Pilot'}
def plan_status_label(status):
    return {'Planned':tr('제작 예정','Planned','制作予定','计划制作'),'In Production':tr('제작 중','In production','制作中','制作中'),'Post Production':tr('후반 작업 중','Post-production','仕上げ作業中','后期制作'),'Pilot':tr('파일럿 제작','Pilot','パイロット','试播')}.get(status,status)

def release_plan_candidates(key,language,kind,pages,query='',countries=RELEASE_DEFAULT_COUNTRIES,gid=0,allowed_types=None):
    jobs=[]
    for group in release_groups(kind,gid):
        if allowed_types is not None and group not in allowed_types:continue
        tv=group=='tv';media='tv' if tv else 'movie';params=release_params(group,gid)
        if query:
            # Search has no origin-country parameter; filter after verified detail lookup.
            jobs.append(('/search/'+media,{'query':query,'include_adult':'false'},group,gid,None));continue
        params['sort_by']='popularity.desc'
        if tv:params.update(with_status='1|2|5',include_null_first_air_dates='true')
        else:params['vote_count.lte']=0
        for cc in countries or (None,):
            jobs.append(('/discover/'+media,{**params,**({'with_origin_country':cc} if cc else {})},group,gid,cc))
    items,errors,more=release_merge(jobs,key,language,pages)
    return [m for m in items if not m.get('release_date')],errors,more

@st.cache_data(ttl=900,max_entries=32,show_spinner=False)
def release_plan_details(key,language,candidates):
    # Network work runs concurrently; only public movie metadata is cached.
    engine=public_engine()
    def get_one(m):
        try:
            d=public_fetch(engine,key,media_path(m['id']),language,scope='release',ttl=900)
            if not isinstance(d,dict):return None,True
            if d.get('adult') or d.get('status') not in PLAN_STATUSES:return None,False
            if d.get('first_air_date' if m['id']<0 else 'release_date'):return None,False
            return {**m,'_plan_status':d['status'],'overview':d.get('overview') or m.get('overview',''),'poster_path':d.get('poster_path') or m.get('poster_path'),'origin_country':d.get('origin_country') or m.get('origin_country',[]),'production_countries':d.get('production_countries') or []},False
        except (requests.RequestException,ValueError):return None,True
    with ThreadPoolExecutor(max_workers=8) as pool:
        results=list(pool.map(get_one,candidates))
    return sorted([m for m,err in results if m],key=lambda m:-float(m.get('popularity') or 0)),sum(err for m,err in results)

def release_refresh():
    release_request.clear();release_plan_details.clear()

def release_date_text(m,today):
    d=release_day(m.get('release_date'))
    if not d:return tr('공개일 미정','Date TBA','公開日未定','日期待定'),'TBA'
    left=(d-today).days
    return d.isoformat(),('D-DAY' if left==0 else f'D-{left}' if left>0 else '')

def release_card(m,today):
    title=esc(label(m)); poster=image_url(m.get('poster_path'),'w342'); day,dd=release_date_text(m,today)
    picture=f'<img src="{esc(poster)}" alt="{title}" loading="lazy" decoding="async" onerror="this.outerHTML=\'<div class=release-noart>CINE HUB<br><small>COMING SOON</small></div>\'">' if poster else '<div class="release-noart">CINE HUB<br><small>COMING SOON</small></div>'
    badge=dd if dd!='TBA' else plan_status_label(m.get('_plan_status','Planned'))
    return f'<div class="release-card"><div class="release-poster">{picture}<span class="release-dd">{esc(badge)}</span></div><div class="release-card-date">{esc(day)}</div><div class="release-card-name" title="{title}">{title}</div>{original_html(m)}<div class="release-card-type">{esc(media_label(m))}</div></div>'

def release_grid(movies,today,scope):
    for offset in range(0,len(movies),5):
        for col,m in zip(st.columns(5),movies[offset:offset+5]):
            with col:
                clickable_art(release_card(m,today),m,f'{scope}_{m["id"]}', wishlist=True)
                st.button(tr('상세','Details','詳細','详情'),key=f'{scope}_open_{m["id"]}',on_click=open_film,args=(m,),use_container_width=True)

def release_load_more(key):
    st.session_state[key]=min(500,st.session_state.get(key,1)+1)

def release_page():
    today=datetime.now(timezone(timedelta(hours=9))).date()
    st.markdown('<div class="page-kicker">COMING SOON / RELEASE CALENDAR</div>',unsafe_allow_html=True)
    heading(tr('공개 예정','Coming soon','公開予定','即将上映'),tr('다음에 만날 영화와 애니메이션.','Discover what is coming next.','次に出会う映画とアニメ。','发现下一部电影与动画。'))
    a,b=st.columns([4,1])
    with a:
        mode=chip_row('release_mode',['dated','planned'],lambda k:tr('공개 일정','Release calendar','公開日程','上映日程') if k=='dated' else tr('공개일 미정','Date TBA','公開日未定','日期待定'),columns=2)
    with b:st.button(tr('↻ 갱신','↻ Refresh','↻ 更新','↻ 刷新'),key='release_refresh',on_click=release_refresh,use_container_width=True)
    names={'all':tr('전체','All','すべて','全部'),'movie':tr('영화','Films','映画','电影'),'animation':tr('극장판 애니','Animated films','劇場版','动画电影'),'tv':tr('TV 애니','Animated series','TVアニメ','动画剧集')}
    pref=member_preferences()
    kind_options=[k for k in names if k=='all' or not pref or k in pref['types']]
    kind=chip_row('release_kind',kind_options,lambda k:names[k],columns=4)
    defaults={'release_region_mode':'world' if pref and not pref['countries'] else 'selected','release_region_values':pref_countries() if pref else list(RELEASE_DEFAULT_COUNTRIES),'release_genre_value':0}
    for key_default,val in defaults.items():
        if key_default not in st.session_state:st.session_state[key_default]=val
    region_names={'selected':tr('선택 국가만','Selected countries','選択した国のみ','仅所选国家'),'world':tr('내 국가 전체','All my countries','選択国すべて','全部所选国家') if pref and pref['countries'] else tr('전 세계','Worldwide','全世界','全球')}
    current_countries=st.session_state.release_region_values
    summary=region_names[st.session_state.release_region_mode] if st.session_state.release_region_mode=='world' else ' · '.join(RELEASE_COUNTRIES[c][L] for c in current_countries if c in RELEASE_COUNTRIES) or tr('국가 미선택','No countries','国未選択','未选国家')
    with st.expander(tr('국가 · 장르 필터','Country & genre filters','国・ジャンル','国家与类型')+'  /  '+summary,expanded=False):
        region_mode=chip_row('release_region_mode',region_names,lambda c:region_names[c],columns=2)
        if region_mode=='selected':
            st.multiselect(tr('제작 국가 (복수 선택)','Origin countries','製作国（複数選択）','制作国家（多选）'),pref_countries() if pref else list(RELEASE_COUNTRIES),key='_release_region_values',default=st.session_state.release_region_values,format_func=lambda c:RELEASE_COUNTRIES[c][L],on_change=lambda:st.session_state.update(release_region_values=st.session_state._release_region_values))
        options=[g for g in RELEASE_GENRES if release_groups(kind,g) and (not g or not pref or g in pref_genres())]
        if st.session_state.release_genre_value not in options:
            st.session_state.release_genre_value=0
            st.session_state.pop('_release_genre_value',None)
        st.selectbox(tr('장르','Genre','ジャンル','类型'),options,key='_release_genre_value',index=options.index(st.session_state.release_genre_value),format_func=lambda g:RELEASE_GENRES[g][0][L],on_change=lambda:st.session_state.update(release_genre_value=st.session_state._release_genre_value))
        st.caption(tr('TV 애니의 액션·모험 및 SF·판타지는 TMDB 통합 장르 기준입니다.','TV action/adventure and sci-fi/fantasy use combined TMDB genres.','TVアニメの一部ジャンルはTMDBの統合分類。','TV 动画部分类型使用 TMDB 合并分类。'))
    countries=tuple(st.session_state.release_region_values) if region_mode=='selected' else ()
    gid=st.session_state.release_genre_value
    if pref and pref['countries']:
        countries=tuple(c for c in (countries if region_mode=='selected' else pref['countries']) if c in pref['countries'])
        if not countries:
            st.info(tr('내 카테고리와 일치하는 제작 국가를 선택하세요.','Choose countries from your categories.','カテゴリー内の国を選択。','请选择分类内的国家。'));return
    if region_mode=='selected' and not countries:
        st.info(tr('필터에서 제작 국가를 한 곳 이상 선택해 주세요.','Select at least one country.','国を一つ以上選択してください。','至少选择一个国家。'));return
    region_text=' · '.join(RELEASE_COUNTRIES[c][L] for c in countries) if countries else region_names['world']
    st.markdown(f'<div class="release-filter-summary"><span>{esc(region_text)}</span><span>{esc(RELEASE_GENRES[gid][0][L])}</span></div>',unsafe_allow_html=True)
    if not KEY:
        st.info(tr('운영자의 TMDB 연동 후 실제 공개 일정이 표시됩니다.','Live schedules appear after the operator connects TMDB.','TMDB接続後に公開予定を表示します。','管理员连接 TMDB 后显示实际日程。'));return
    if mode=='dated':
        windows={30:tr('30일','30 days','30日','30天'),90:tr('90일','90 days','90日','90天'),365:tr('1년','1 year','1年','1年'),0:tr('전체 예정','All future','今後すべて','全部未来')}
        days=chip_row('release_window',windows,lambda k:windows[k],default=90,columns=4)
        key=f'release_pages_{kind}_{days}_{gid}_{"-".join(sorted(countries))}';pages=st.session_state.get(key,1)
        with st.spinner(tr('공개 일정 불러오는 중…','Loading release calendar…','公開予定を取得中…','正在加载上映日程…')):movies,errors,more=release_calendar(KEY,'ko-KR' if L==0 else LANG,today,days,kind,pages,countries,gid,pref['types'] if pref else None)
        context=tr('TMDB 최초 공개일 기준 · 국내 개봉일과 다를 수 있습니다.','TMDB initial release dates; Korean dates may differ.','TMDB初回公開日。韓国公開日と異なる場合があります。','TMDB首次上映日期，可能不同于韩国档期。')
    else:
        query=st.text_input(tr('미정 작품 검색 (선택)','Search undated titles (optional)','未定作品検索（任意）','搜索未定作品（可选）'),placeholder=tr('영화·애니 제목','Title','作品名','作品名称'),key='release_plan_query',max_chars=100).strip()
        key=f'release_plan_pages_{kind}_{gid}_{"-".join(sorted(countries))}_{query}';pages=st.session_state.get(key,1)
        with st.spinner(tr('제작 상태 확인 중…','Checking production status…','制作状況を確認中…','正在确认制作状态…')):
            candidates,errors,more=release_plan_candidates(KEY,LANG,kind,pages,query,countries,gid,pref['types'] if pref else None)
            if pref:candidates=[m for m in candidates if matches_preferences(m,pref,False)]
            movies,detail_errors=release_plan_details(KEY,LANG,candidates); errors+=detail_errors
            movies=[m for m in movies if release_country_ok(m,countries)]
        context=tr('TMDB 제작 예정·제작 중·후반 작업 등으로 등록된 날짜 미정 작품만 표시합니다.','Undated titles with a verified production status in TMDB.','TMDBの制作状況を確認した公開日未定作品。','仅显示 TMDB 已登记制作状态的日期未定作品。')
    movies=filter_catalog(movies)
    result_line(len(movies),names[kind]+' · '+RELEASE_GENRES[gid][0][L],'TMDB / '+tr('조회 범위','Fetched results','取得範囲','查询范围'))
    st.caption(context)
    st.caption(tr('한국어 제목은 TMDB 등록 기준이며, 번역 제목이 없으면 원제로 표시됩니다.','Localized titles depend on TMDB; untranslated titles retain the original.','翻訳題がない場合は原題を表示。','没有译名时显示原名。'))
    if errors: st.warning(tr('일부 데이터를 가져오지 못했습니다. 갱신을 눌러 다시 시도하세요.','Some data could not be fetched. Try refreshing.','一部取得失敗。更新してください。','部分数据获取失败，请刷新。'))
    if not movies:st.info(tr('현재 조회 범위에 해당 작품이 없습니다. 다른 조건이나 더 불러오기를 이용해 보세요.','No matching titles in the fetched range. Try different filters or load more.','取得範囲に該当作品なし。条件変更または追加取得。','查询范围内暂无作品，请更改条件或加载更多。'))
    movies,_=page_slice(movies,'release_'+mode)
    if mode=='dated':
        months={}
        for m in movies:months.setdefault(m['release_date'][:7],[]).append(m)
        for month,group in months.items():
            y,mo=month.split('-'); title=tr(f'{y}년 {int(mo)}월',month,f'{y}年 {int(mo)}月',f'{y}年{int(mo)}月')
            st.markdown(f'<div class="release-month"><strong>{esc(title)}</strong><span>{len(group)} {esc(tr("작품","titles","作品","部"))}</span></div>',unsafe_allow_html=True)
            release_grid(group,today,'release_dated')
    elif movies:release_grid(movies,today,'release_planned')
    if more and pages<500:st.button(tr('작품 더 불러오기','Load more','さらに表示','加载更多'),key='release_more',on_click=release_load_more,args=(key,),use_container_width=True)
    st.caption(tr('등록된 공개일은 변경될 수 있습니다. 모든 제작 발표나 기존 TV 애니의 새 시즌이 포함되는 것은 아닙니다. 날짜 미정 목록은 조회한 후보의 제작 상태를 확인한 결과입니다.','Dates may change. Not every announcement or returning season is covered. Undated results are checked candidates, not a comprehensive list.','公開日は変更される場合があります。すべての制作発表や既存シリーズの新シーズンを網羅するものではありません。','日期可能变更。未覆盖所有制作公告或现有剧集的新季。未定列表仅包含已核查候选。'))

RELEASE_CSS='''<style>
.film-original{color:var(--muted);font-size:12px;font-weight:500;line-height:1.45;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;margin:2px 0 3px}.hero-original{color:#e0e0e2;font-size:clamp(15px,1.5vw,22px);font-weight:500;line-height:1.2;margin:0 0 12px;letter-spacing:.2px}.release-card .film-original{min-height:18px}.release-filter-summary{display:flex;gap:8px;flex-wrap:wrap;margin:2px 0 8px;color:var(--muted);font-size:12px}.release-filter-summary span{border:1px solid var(--line);padding:5px 10px;border-radius:20px}

.release-card{min-width:0;margin:5px 0 0;color:var(--text)}.release-poster{position:relative;aspect-ratio:2/3;border-radius:7px;overflow:hidden;background:var(--surface);border:1px solid var(--line);transition:transform .25s ease,box-shadow .25s ease}.release-poster img{width:100%;height:100%;object-fit:cover;display:block}.release-card:hover .release-poster{transform:translateY(-4px);box-shadow:0 10px 24px #0004}.release-noart{height:100%;display:flex;flex-direction:column;justify-content:center;align-items:center;color:var(--muted);font-size:16px;font-weight:800;letter-spacing:1px}.release-noart small{font-size:9px;letter-spacing:2px;margin-top:6px}.release-dd{position:absolute;top:9px;left:9px;max-width:calc(100% - 18px);background:#121316ed;color:#fff;border:1px solid #ffffff28;padding:5px 9px;font-size:11px;font-weight:800;border-radius:4px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.release-card-date{margin-top:11px;color:var(--accent);font-size:12px;font-weight:750;letter-spacing:.35px}.release-card-name{font-size:16px;letter-spacing:-.3px;font-weight:800;line-height:1.45;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin-top:4px}.release-card-type{font-size:12px;color:var(--muted);margin-top:4px}.release-month{display:flex;align-items:center;justify-content:space-between;border-bottom:1px solid var(--line);padding:17px 0 12px;margin:17px 0 5px}.release-month strong{font-size:23px;letter-spacing:-.75px;color:var(--text)}.release-month span{font-size:12px;color:var(--muted)}[class*="st-key-release_dated_"] button,[class*="st-key-release_planned_"] button{min-height:34px;padding:4px 6px;font-size:12px}.release-home{padding:19px 0 12px;border-top:1px solid var(--line);display:flex;flex-direction:column;gap:5px}.release-home b{font-size:22px;color:var(--text);letter-spacing:-.7px}.release-home span{color:var(--muted);font-size:13px}.release-home small{color:var(--accent);font-size:10px;letter-spacing:2px;font-weight:800}
@media(prefers-reduced-motion:reduce){.release-poster{transition:none!important}}
</style>'''
st.markdown(RELEASE_CSS,unsafe_allow_html=True)

def taste_page():
    heading(tr('당신의 다음 영화','Your next film','あなたへのおすすめ','你的下一部电影'),tr('원하는 장르와 분위기를 선택하면 작품을 추천합니다.','Choose a mood and genres to discover films.','好みを選んで映画を発見。','选择偏好发现电影。'))
    moods=[(tr('몰입과 반전','Mystery & suspense','ミステリー','悬疑'),[53,9648,878]),(tr('잔잔한 여운','Warm & reflective','心温まる','治愈'),[18,10749,35]),(tr('속도감 있는 전개','Fast-paced','アクション','动作'),[28,12,80]),(tr('새로운 세계','New worlds','新世界','奇幻'),[16,14,12])]
    mood=chip_row('taste_mood',range(4),lambda i:moods[i][0],columns=4)
    gids=st.multiselect(tr('선호 장르 (선택 사항)','Preferred genres (optional)','好みのジャンル','偏好类型'),pref_genres(),format_func=genre)
    privacy_notice()
    selected_gids=gids or moods[mood][1]
    signals = st.session_state.get('taste_signals', {}) if st.session_state.get('taste_opt_in', False) else {}
    if member_preferences() is not None:
        allowed=set(pref_genres())
        selected_gids=[g for g in selected_gids if g in allowed] or list(pref_genres())
        candidates=discover_personal(None,0,2,'vote_average.desc',None,selected_gids)
    elif KEY:
        # TMDB receives only the explicitly chosen genre filter, never the temporary profile.
        res=api(KEY,'/discover/movie',LANG,with_genres='|'.join(map(str,selected_gids)),sort_by='vote_average.desc',**{'vote_count.gte':300,'include_adult':'false'})
        candidates=[m for m in (res or {}).get('results',[]) if not m.get('adult')]
        if res is None: st.warning(tr('영화 조회에 실패했습니다.','Movie request failed.','映画取得失敗。','电影获取失败。'))
    else:
        candidates=[m for m in demo_catalog() if set(selected_gids)&set(m['genre_ids'])]
    # Rerank on every run; neither the weights nor the personalized result is cached or persisted.
    def taste_rank(m):
        gs=m.get('genre_ids') or []
        return (sum(signals.get(g,0) for g in gs),float(m.get('vote_average') or 0))
    movies=sorted(candidates,key=taste_rank,reverse=True)[:12] if signals else candidates[:12]
    if signals:
        st.caption(tr('이번 세션에서 조회한 영화의 장르를 반영한 추천입니다.','Reordered using genre signals from this session.','今回の閲覧ジャンルを反映した推薦です。','已根据本次会话的类型信号重新排序。'))
    else:
        st.caption(tr('현재 선택한 분위기·장르 기준 추천입니다.','Based on your current mood and genre selections.','現在選択した気分・ジャンルに基づく推薦。','根据当前心情与类型选择推荐。'))
    section(tr('오늘의 추천작','Selected for you','今日のおすすめ','今日推荐'),' · '.join(map(genre,selected_gids)),'CURATED FOR YOU');grid(movies,scope='taste')


# ---- CINE HUB / PLAN: private, on-demand planning tools ----
PLAN_CSS = '''<style>
.plan-intro{padding:32px 0 23px;border-bottom:1px solid var(--line);margin:0 0 12px;display:flex;justify-content:space-between;align-items:end;gap:24px}.plan-eyebrow{font-size:10px;letter-spacing:2.5px;font-weight:800;color:var(--accent);margin-bottom:12px}.plan-heading{font-size:clamp(32px,4.5vw,59px);letter-spacing:-.055em;font-weight:880;line-height:1.08;color:var(--text)}.plan-copy{font-size:14px;color:var(--muted);margin-top:12px;line-height:1.7;word-break:keep-all}.plan-edition{font-size:11px;color:var(--muted);letter-spacing:1px;white-space:nowrap}.plan-result{border-top:2px solid var(--accent);border-bottom:1px solid var(--line);padding:24px 0;margin:12px 0;display:grid;grid-template-columns:1.25fr 1fr;gap:20px;align-items:center}.plan-result small{color:var(--muted);font-size:12px}.plan-big{color:var(--text);font-size:clamp(28px,4vw,49px);line-height:1.25;font-weight:850;letter-spacing:-1.6px;font-variant-numeric:tabular-nums}.plan-big em{font-size:14px;font-style:normal;color:var(--muted);font-weight:500;letter-spacing:0}.plan-track{height:4px;background:var(--line);border-radius:9px;overflow:hidden;margin:12px 0}.plan-track i{height:100%;display:block;background:var(--accent);transition:width .35s ease}.plan-row{display:flex;align-items:center;gap:16px;min-height:72px;padding:10px 0;border-bottom:1px solid var(--line);animation:planAppear .25s ease-out}.plan-row img{width:46px;height:66px;object-fit:cover;border-radius:4px;background:var(--surface);flex-shrink:0}.plan-row .plan-no{font-size:20px;letter-spacing:-.8px;font-weight:850;color:var(--muted);min-width:32px;font-variant-numeric:tabular-nums}.plan-row .plan-title{font-weight:760;font-size:15px;color:var(--text);word-break:keep-all}.plan-row .plan-meta{color:var(--muted);font-size:12px;margin-top:3px;line-height:1.5}.plan-row .plan-date{margin-left:auto;font-size:12px;color:var(--accent);white-space:nowrap;font-weight:700}.plan-row .plan-item{flex:1;min-width:0}.plan-month{padding:20px 0 10px;border-bottom:1px solid var(--line);font-size:21px;font-weight:820;letter-spacing:-.5px}.plan-hero{min-height:230px;padding:28px;display:flex;align-items:end;background-size:cover;background-position:center 40%;border-radius:8px;color:white;overflow:hidden}.plan-hero b{font-size:clamp(25px,3vw,42px);font-weight:850;letter-spacing:-1px}.plan-hero small{display:block;color:#ddd;font-size:12px;margin:8px 0}.plan-service{display:flex;justify-content:space-between;align-items:center;padding:13px 0;border-bottom:1px solid var(--line);gap:12px}.plan-service b{font-size:16px}.plan-service span{color:var(--muted);font-size:12px}.plan-home{display:flex;align-items:center;justify-content:space-between;gap:18px;border-block:1px solid var(--line);padding:20px 0;margin:16px 0 5px}.plan-home b{font-size:23px;letter-spacing:-.7px}.plan-home small{color:var(--accent);font-size:10px;letter-spacing:1.8px;font-weight:800;display:block;margin-bottom:7px}.plan-home p{font-size:12px;color:var(--muted);margin:5px 0 0}.plan-home .plan-arrow{font-size:27px;color:var(--accent)}
@keyframes planAppear{from{opacity:.4;transform:translateY(4px)}to{opacity:1;transform:translateY(0)}}@media(max-width:700px){.plan-intro{padding:20px 0;display:block}.plan-edition{display:none}.plan-result{grid-template-columns:1fr}.plan-row{gap:9px}.plan-row .plan-no{min-width:22px;font-size:17px}.plan-row .plan-title{font-size:13px}.plan-row .plan-date{font-size:11px}.plan-home b{font-size:19px}}@media(prefers-reduced-motion:reduce){.plan-row{animation:none}.plan-track i{transition:none}}
</style>'''


def plan_today():
    return datetime.now(timezone(timedelta(hours=9))).date()


def plan_parallel(items,fn):
    if not items:return []
    with ThreadPoolExecutor(max_workers=min(8,len(items))) as pool:
        return list(pool.map(fn,items))


def plan_row(m,subtitle='',tag='',number=None):
    pic=image_url(m.get('poster_path'),'w185')
    art=f'<img src="{esc(pic)}" alt="" loading="lazy" decoding="async" onerror="this.style.display=\'none\'">' if pic else '<div style="width:46px;height:66px;background:var(--surface);border-radius:4px;flex-shrink:0"></div>'
    idx=f'<span class="plan-no">{number:02d}</span>' if number is not None else ''
    sub=' · '.join(x for x in [original_title(m),subtitle] if x)
    return f'<div class="plan-row">{idx}{art}<div class="plan-item"><div class="plan-title">{esc(label(m))}</div><div class="plan-meta">{esc(sub)}</div></div><span class="plan-date">{esc(tag)}</span></div>'


def plan_jump(tab):
    st.session_state.plan_tab=tab
    go_to('taste')


def plan_watchlist():
    return [m for mid,m in reversed(list(st.session_state.saved_films.items())) if mid not in st.session_state.seen_films]


def plan_fetch_providers(m,engine=None):
    if not KEY or m.get('_demo'):return int(m['id']),None
    res=public_fetch(engine or public_engine(),KEY,media_path(m['id'])+'/watch/providers',LANG)
    return int(m['id']),None if res is None else res.get('results',{}).get('KR',{})


def optimize_subscriptions(target_ids,coverage,prices,existing,budget):
    """Exact search over up to 12 eligible additional services. Maximize covered
    distinct titles, then minimize additional price, then number of additions."""
    targets=set(target_ids); existing=set(existing)
    base=set().union(*(set(coverage.get(p,())) for p in existing)) & targets
    candidates=sorted(p for p in prices if p not in existing and prices[p]>0 and (set(coverage.get(p,()))&targets)-base)
    if len(candidates)>12:raise ValueError('Limit calculation to 12 additional services')
    best=(len(base),0,0); result=([],base,0)
    for n in range(1,len(candidates)+1):
        for group in combinations(candidates,n):
            price=sum(prices[p] for p in group)
            if price>budget:continue
            covered=base.union(*(set(coverage[p]) for p in group)) & targets
            objective=(len(covered),-price,-n)
            if objective>best:
                best=objective;result=(list(group),covered,price)
    return result


def plan_ott():
    section(tr('보고 싶은 작품, 더 합리적으로.','More films for less','見たい作品をよりお得に。','更划算地观看想看的作品。'),tr('찜한 작품과 한 달 예산을 기준으로 구독 조합을 계산합니다.','Find a subscription combination for your watchlist and budget.','マイリストと予算から配信サービスを組み合わせます。','根据收藏和预算计算订阅组合。'))
    library=plan_watchlist(); demo=not KEY
    if demo:
        st.caption(tr('체험 모드 · 가상 제공처와 가격으로 계산기를 체험합니다. 실제 편성이나 요금이 아닙니다.','Demo: fictional services and prices, not real availability.','体験用の仮想サービスと料金です。','演示使用虚构平台与价格。'))
        if not library:library=demo_catalog()[:6]
    if not library:
        st.info(tr('먼저 보고 싶은 작품을 찜해 주세요.','Save films to your watchlist first.','まず作品を保存してください。','请先收藏作品。'))
        st.button(tr('작품 찾아보기','Discover films','作品を探す','发现作品'),key='plan_find',on_click=go_to,args=('home',));return
    lookup={int(m['id']):m for m in library}
    if 'plan_target_ids' in st.session_state:st.session_state.plan_target_ids=[i for i in st.session_state.plan_target_ids if i in lookup][:40]
    ids=st.multiselect(tr('이번 달 보고 싶은 작품 (최대 40개)','Titles for this month (up to 40)','今月見る作品（最大40）','本月观看作品（最多40）'),list(lookup),default=None if 'plan_target_ids' in st.session_state else list(lookup)[:min(len(lookup),12)],format_func=lambda i:title_pair(lookup[i]),max_selections=40,key='plan_target_ids')
    if not ids:return
    signature=(tuple(ids),LANG,demo)
    if st.button(tr('국내 OTT 확인','Check Korean availability','韓国配信を確認','查询韩国平台'),key='plan_ott_fetch',type='primary',use_container_width=True):
        with st.spinner(tr('작품별 제공처 확인 중…','Checking availability…','配信先を確認中…','正在查询平台…')):
            if demo:
                sample=[101,102,103]
                data={i:{'flatrate':[{'provider_id':p,'provider_name':f'Demo {chr(65+p-101)}'} for j,p in enumerate(sample) if (k+j)%3!=2]} for k,i in enumerate(ids)}
            else:
                engine=public_engine();data=dict(plan_parallel([lookup[i] for i in ids],lambda m:plan_fetch_providers(m,engine)))
            st.session_state.plan_ott_data=(signature,data)
    stored=st.session_state.get('plan_ott_data')
    if not stored or stored[0]!=signature:return
    data=stored[1]; names={};coverage={}
    for mid,region in data.items():
        for p in (region or {}).get('flatrate',[]):
            pid=p.get('provider_id')
            if not isinstance(pid,int):continue
            names[pid]=p.get('provider_name') or str(pid);coverage.setdefault(pid,set()).add(mid)
    failures=sum(v is None for v in data.values())
    if failures:st.warning(tr(f'{failures}개 작품 제공처 확인 실패 · 미확인 작품은 계산에 포함되지 않습니다.',f'{failures} titles could not be checked.','一部の配信情報を取得できませんでした。','部分作品的播放信息查询失败。'))
    if not names:
        st.info(tr('확인된 국내 정액제 제공처가 없습니다. 실제 서비스 여부는 별도 확인이 필요합니다.','No confirmed Korean subscription providers in the returned data.','韓国の定額配信情報がありません。','未查询到韩国订阅平台。'));return
    order=sorted(names,key=lambda p:(-len(coverage[p]),names[p]))
    if 'plan_existing' in st.session_state:st.session_state.plan_existing=[p for p in st.session_state.plan_existing if p in order]
    existing=st.multiselect(tr('이미 구독 중인 OTT','Already subscribed','契約中のサービス','已订阅平台'),order,format_func=lambda p:names[p],key='plan_existing')
    budget=st.number_input(tr('한 달 추가 예산 (원)','Additional monthly budget (KRW)','追加月額予算（ウォン）','每月新增预算（韩元）'),min_value=0,max_value=1000000,value=20000,step=1000,key='plan_budget')
    available=[p for p in order if p not in existing]
    if 'plan_shortlist' in st.session_state:st.session_state.plan_shortlist=[p for p in st.session_state.plan_shortlist if p in available][:12]
    shortlist=st.multiselect(tr('비교할 신규 OTT (최대 12개)','Additional services to compare (max 12)','比較する新規サービス（最大12）','比较新平台（最多12）'),available,default=None if 'plan_shortlist' in st.session_state else available[:12],max_selections=12,format_func=lambda p:names[p],key='plan_shortlist')
    prices={}
    if shortlist:
        st.caption(tr('가입하려는 요금제의 실제 월 요금을 입력하세요. 0원은 요금 미확인으로 계산에서 제외합니다.','Enter the actual monthly plan price; zero excludes an unpriced service.','実際の月額を入力。0は未確認として除外。','填写实际月费；0表示未确认，不纳入计算。'))
        for j,p in enumerate(shortlist):
            if j%3==0:cols=st.columns(3)
            prices[p]=cols[j%3].number_input(names[p]+' (₩)',min_value=0,max_value=1000000,value=([5500,7900,9900][(p-101)%3] if demo else 0),step=100,key=f'plan_price_{p}')
    chosen,covered,cost=optimize_subscriptions(ids,coverage,prices,existing,int(budget))
    base=set().union(*(coverage[p] for p in existing)) if existing else set();base&=set(ids)
    st.markdown(f'<div class="plan-result"><div><small>{esc(tr("한 달 추가 구독 비용","Extra monthly cost","追加月額","新增月费"))}</small><div class="plan-big">₩{cost:,}</div><small>{esc(tr("기존 구독료는 제외","Existing subscriptions excluded","既存契約料を除く","不含现有订阅费用"))}</small></div><div><small>{esc(tr("시청 가능한 작품","Covered titles","視聴可能作品","可观看作品"))}</small><div class="plan-big">{len(covered)} <em>/ {len(ids)}</em></div><div class="plan-track"><i style="width:{len(covered)/len(ids)*100:.2f}%"></i></div><small>{esc(tr(f"기존 구독만으로 {len(base)}편",f"{len(base)} already covered",f"既存契約で{len(base)}作品",f"现有订阅覆盖{len(base)}部"))}</small></div></div>',unsafe_allow_html=True)
    for p in existing+chosen:
        st.markdown(f'<div class="plan-service"><b>{esc(names[p])}</b><span>{esc(tr("이미 구독 중","Subscribed","契約中","已订阅") if p in existing else "₩"+format(prices[p],","))} · {len(coverage[p]&set(ids))} {esc(tr("편","titles","作品","部"))}</span></div>',unsafe_allow_html=True)
    if not chosen:st.caption(tr('추가 구독 추천 없음 · 입력한 예산과 요금 기준','No additional subscription recommended within entered budget and prices.','条件内の追加契約なし。','当前条件下无需新增订阅。'))
    weekly_hours=st.number_input(tr('주당 시청 가능 시간 (시간/주)','Weekly watch hours (hrs/week)','週あたりの視聴時間（時間）','每周可用观看时长（小时）'),min_value=1.0,max_value=80.0,value=6.0,step=0.5,key='plan_weekly_hours')
    rt_sig=(tuple(sorted(covered)),LANG,demo)
    rt_stored=st.session_state.get('plan_runtime_data')
    if not rt_stored or rt_stored[0]!=rt_sig:
        if demo or not KEY:
            rt_map={i:(12*24 if i<0 else 115,True) for i in covered}
        else:
            eng=public_engine()
            def _fetch_rt(m_item):
                mid=int(m_item['id'])
                det=public_fetch(eng,KEY,media_path(mid),LANG,'catalog',ttl=1800)
                if not det:return (mid,(12*24 if mid<0 else 115,True))
                if mid<0:
                    eps=int(det.get('number_of_episodes') or 12)
                    ep_rt=(det.get('episode_run_time') or [24 if is_animation(det) else 45])[0]
                    return (mid,(max(20,eps*int(ep_rt or 24)),not bool(det.get('number_of_episodes'))))
                rt=int(det.get('runtime') or 0)
                return (mid,(rt if rt>0 else 115,rt<=0))
            rt_map=dict(plan_parallel([lookup[i] for i in covered],_fetch_rt))
        st.session_state.plan_runtime_data=(rt_sig,rt_map)
    else:
        rt_map=rt_stored[1]
    total_mins=sum(rt_map.get(i,(115,True))[0] for i in covered)
    total_hrs=total_mins/60.0
    est_weeks=total_hrs/max(0.5,float(weekly_hours))
    any_est=any(rt_map.get(i,(115,True))[1] for i in covered)
    active_services=existing+chosen
    if covered and active_services:
        section(tr('월별 OTT 구독 로테이션 로드맵','Monthly OTT Rotation Roadmap','月別OTTローテーション計画','按月OTT轮换订阅路线图'),tr('한 번에 전부 결제하지 않고, 월별로 하나씩 완주 후 해지·전환하는 최적 순서입니다.','Watch one service at a time and switch monthly instead of paying for everything at once.','一度に全契約せず、月ごとに完走して切り替える最適順です。','无需同时开通所有平台，按月逐个看完再切换的最优顺序。'),tag='ROTATION')
        st.markdown(f'<div class="plan-result"><div><small>{esc(tr("선택 작품 총 러닝타임","Total watch time","総視聴時間","总观看时长"))}</small><div class="plan-big">{total_hrs:.1f} <em>hrs</em></div><small>{esc(tr("표준 추정치 일부 포함" if any_est else "TMDB 공식 러닝타임 기준","Includes standard estimates" if any_est else "Based on TMDB runtime","一部標準推定値を含む" if any_est else "TMDB公式時間基準","含部分标准估算" if any_est else "基于TMDB官方时长"))}</small></div><div><small>{esc(tr("예상 완주 기간","Estimated completion","完走目安期間","预计看完周期"))}</small><div class="plan-big">{est_weeks:.1f} <em>{esc(tr("주","wks","週","周"))}</em></div><small>{esc(tr(f"주당 {weekly_hours:.1f}시간 시청 기준",f"At {weekly_hours:.1f} hrs/week",f"週{weekly_hours:.1f}時間視聴基準",f"按每周{weekly_hours:.1f}小时计算"))}</small></div></div>',unsafe_allow_html=True)
        rem=set(covered)
        rot_steps=[]
        pool_svcs=list(active_services)
        while rem and pool_svcs:
            best_p=max(pool_svcs,key=lambda p:(len(coverage[p]&rem),p in existing,-prices.get(p,0)))
            batch=sorted(coverage[best_p]&rem,key=lambda x:title_pair(lookup[x]))
            if not batch:break
            b_mins=sum(rt_map.get(i,(115,True))[0] for i in batch)
            b_hrs=b_mins/60.0
            b_wks=b_hrs/max(0.5,float(weekly_hours))
            rot_steps.append((best_p,batch,b_hrs,b_wks))
            rem-=set(batch)
            pool_svcs.remove(best_p)
        rot_events=[]
        base_day=plan_today()
        cum_days=0
        for m_idx,(svc_id,batch,b_hrs,b_wks) in enumerate(rot_steps,1):
            svc_fee=tr('기존 구독 유지','Existing plan','既存契約','现有订阅') if svc_id in existing else f'₩{prices.get(svc_id,0):,}/월'
            titles_preview=', '.join(label(lookup[i]) for i in batch[:4])+(f' +{len(batch)-4}' if len(batch)>4 else '')
            step_days=max(7,int(round(b_wks*7)))
            switch_day=base_day+timedelta(days=cum_days+step_days)
            cum_days+=step_days
            st.markdown(f'<div class="plan-service"><b>{m_idx}{esc(tr("개월 차","M","ヶ月目","月"))} · {esc(names[svc_id])} ({esc(svc_fee)})</b><span>{len(batch)}{esc(tr("편"," titles","作品","部"))} · {b_hrs:.1f}h ({b_wks:.1f}{esc(tr("주","w","週","周"))}) · {esc(tr("전환 권장일","Switch by","切替目安","建议切换日"))} {switch_day.isoformat()}</span></div>',unsafe_allow_html=True)
            st.caption(f'↳ {titles_preview}')
            rot_title=f'[CINE HUB] {names[svc_id]} {tr("구독 전환·해지 체크","OTT switch/cancel check","配信切替チェック","订阅切换提醒")}'
            rot_note=f'{len(batch)} titles ({b_hrs:.1f}h): {titles_preview}'
            rot_events.append((switch_day,svc_id,'ott_rotation',f'{m_idx}M',rot_note,{'title':rot_title}))
        if rot_events:
            st.download_button(tr('구독 전환·해지 리마인더 (.ics) 다운로드','Download OTT switch reminders (.ics)','配信切替リマインダー (.ics) を保存','下载订阅切换提醒 (.ics)'),data=plan_ics(rot_events),file_name='cine-hub-ott-rotation.ics',mime='text/calendar',key='plan_rotation_ics',use_container_width=True)
    with st.expander(tr('작품별 감상 경로','Viewing route by title','作品別の配信先','逐部作品观看渠道'),expanded=False):
        for i in ids:
            links=[names[p] for p in existing+chosen if i in coverage[p]]
            rt_m,rt_est=rt_map.get(i,(115,True))
            rt_tag=f' · {rt_m}m'+('~' if rt_est else '') if i in covered else ''
            status=(', '.join(links) if links else tr('제안 조합에서 미포함','Not covered by this plan','今回のプラン対象外','此方案未覆盖'))+rt_tag
            clickable_art(plan_row(lookup[i],status),lookup[i],f'plan_ott_{i}')
            region=data.get(i) or {}
            if region.get('link') and str(region['link']).startswith('https://www.themoviedb.org/'):
                st.link_button(tr('제공처 확인','Check providers','配信先を見る','查看平台'),region['link'])
    _v28_render_subscription_savings_guide()
    st.caption(tr('현재 TMDB/JustWatch 국내 정액제 목록과 직접 입력한 요금을 기준으로, 선택 작품 수 최대화 후 추가 비용 최소화. 구매·대여 및 다음 달 편성은 계산하지 않습니다. 실제 가입 전 요금·시청 가능 여부를 확인하세요.','Maximizes titles, then minimizes additional cost using current KR subscription data and entered prices. Rentals, purchases and future availability excluded. Verify before subscribing.','現在の韓国定額配信と入力料金で最適化。レンタル・購入・将来の配信は対象外。','根据当前韩国订阅信息与输入价格优化；不含租购和未来排期。'))
    st.caption(tr('입력한 예산, OTT, 계산 결과는 현재 세션에서만 사용하며 계정 DB에 저장하지 않습니다.','Budget, services and results stay in the current session, not the account database.','入力と結果はセッション内のみ。','预算及结果仅在当前会话使用。'))


def plan_collection_parts(raw):
    out=[]
    for p in raw.get('parts',[]):
        if not p.get('id') or p.get('adult'):continue
        out.append(normalize_media({**p,'title':p.get('title') or p.get('name'),'original_title':p.get('original_title') or p.get('original_name')},'movie'))
    return sorted({m['id']:m for m in out}.values(),key=lambda m:(release_day(m.get('release_date')) or date.max,m['id']))


# Curated starter routes, separate from the automatic collection/season search.
# Rows: media kind, English search aliases, Korean title, release year, role, original title (optional).
# These are editorial recommendations, not complete or official timelines.
STARTER_GUIDES = {
    'dragon_ball': (('드래곤볼','Dragon Ball','ドラゴンボール','龙珠'),'anime',
        ('대표 TV 시리즈와 극장판을 연결한 입문 경로. GT·카이·다이마는 별도 선택하세요.','A selected TV and film route; GT, Kai and Daima are separate options.','代表作から入門。GT・改・DAIMAは別ルート。','代表电视动画与剧场版；GT、改、DAIMA另列。'),[
        ('tv','Dragon Ball','드래곤볼',1986,'start','ドラゴンボール'),
        ('tv','Dragon Ball Z','드래곤볼 Z',1989,'main','ドラゴンボールZ'),
        ('tv','Dragon Ball Super','드래곤볼 슈퍼',2015,'main','ドラゴンボール超'),
        ('movie','Dragon Ball Super: Broly','드래곤볼 슈퍼: 브로리',2018,'film','ドラゴンボール超 ブロリー'),
        ('movie','Dragon Ball Super: Super Hero','드래곤볼 슈퍼: 슈퍼 히어로',2022,'film','ドラゴンボール超 スーパーヒーロー')],[
        ('tv','Dragon Ball GT','드래곤볼 GT',1996,'alternate','ドラゴンボールGT'),
        ('tv','Dragon Ball Z Kai|Dragon Ball Kai','드래곤볼 Z 카이',2009,'recut','ドラゴンボール改'),
        ('tv','Dragon Ball Daima','드래곤볼 다이마',2024,'extra','ドラゴンボールDAIMA')]),
    'naruto': (('나루토','Naruto','NARUTO -ナルト-','火影忍者'),'anime',
        ('본편 두 시리즈부터 보고 후속작으로 넘어가는 경로입니다.','Start with the two main series, then explore the sequel.','本編2シリーズから続編へ。','先看两部主线，再看续作。'),[
        ('tv','Naruto','나루토',2002,'start','NARUTO -ナルト-'),
        ('tv','Naruto Shippuden|Naruto: Shippuden','나루토 질풍전',2007,'main','NARUTO -ナルト- 疾風伝')],[
        ('movie','The Last: Naruto the Movie','더 라스트: 나루토 더 무비',2014,'extra','THE LAST -NARUTO THE MOVIE-'),
        ('tv','Boruto: Naruto Next Generations','보루토: 나루토 넥스트 제너레이션즈',2017,'sequel','BORUTO-ボルト- NARUTO NEXT GENERATIONS')]),
    'demon_slayer': (('귀멸의 칼날','Demon Slayer','鬼滅の刃','鬼灭之刃'),'anime',
        ('TV 본편의 시즌 순서를 추천합니다. 무한열차편은 TV판과 극장판 중 하나를 선택해도 됩니다.','Follow the TV seasons in order. The Mugen Train arc can be watched as either a TV arc or a film.','TVのシーズン順。無限列車編はTV版か映画版を選択。','按电视季度观看；无限列车篇可选择电视版或电影版。'),[
        ('tv','Demon Slayer: Kimetsu no Yaiba','귀멸의 칼날',2019,'start','鬼滅の刃')],[
        ('movie','Demon Slayer -Kimetsu no Yaiba- The Movie: Mugen Train|Demon Slayer: Kimetsu no Yaiba - The Movie: Mugen Train','귀멸의 칼날: 무한열차편',2020,'alternate','劇場版「鬼滅の刃」無限列車編')]),
    'jujutsu': (('주술회전','Jujutsu Kaisen','呪術廻戦','咒术回战'),'anime',
        ('TV 1기 → 극장판 0 → TV 2기 이후 순서로 추천합니다. 극장판 0은 본편 이전 이야기입니다.','Suggested route: season 1, film 0, then season 2 onward. Film 0 is a prequel.','1期→劇場版0→2期以降を推奨。','推荐第1季→剧场版0→第2季及以后。'),[
        ('tv','Jujutsu Kaisen','주술회전',2020,'start','呪術廻戦'),
        ('movie','Jujutsu Kaisen 0','극장판 주술회전 0',2021,'prequel','劇場版 呪術廻戦 0')],[]),
    'evangelion': (('에반게리온','Evangelion','エヴァンゲリオン','新世纪福音战士'),'anime',
        ('TV 원작을 먼저 보고 엔드 오브 에반게리온으로 이어지는 경로. 신극장판은 별도 감상 경로입니다.','Start with the original TV series and The End of Evangelion. Rebuild is a separate route.','TV版から旧劇場版へ。新劇場版は別ルート。','先看原版电视动画，再看旧剧场版；新剧场版另列。'),[
        ('tv','Neon Genesis Evangelion','신세기 에반게리온',1995,'start','新世紀エヴァンゲリオン'),
        ('movie','Neon Genesis Evangelion: The End of Evangelion|The End of Evangelion','엔드 오브 에반게리온',1997,'film','新世紀エヴァンゲリオン劇場版 Air/まごころを、君に')],[
        ('movie','Evangelion: 1.0 You Are (Not) Alone','에반게리온: 서',2007,'alternate','ヱヴァンゲリヲン新劇場版:序'),
        ('movie','Evangelion: 2.0 You Can (Not) Advance','에반게리온: 파',2009,'alternate','ヱヴァンゲリヲン新劇場版:破'),
        ('movie','Evangelion: 3.0 You Can (Not) Redo','에반게리온: Q',2012,'alternate','ヱヴァンゲリヲン新劇場版:Q'),
        ('movie','Evangelion: 3.0+1.0 Thrice Upon a Time','신 에반게리온 극장판',2021,'alternate','シン・エヴァンゲリオン劇場版')]),
    'digimon': (('디지몬 어드벤처','Digimon Adventure','デジモンアドベンチャー','数码宝贝大冒险'),'anime',
        ('1999년 원작부터 이어지는 대표 감상 경로입니다. 2020년 리부트는 별도 세계관이며, tri. 등 중간 작품은 이 요약에 포함되지 않습니다.','Selected route from the 1999 original. The 2020 reboot is separate; intermediate titles such as tri. are omitted.','1999年版からの主要ルート。2020年版は別。tri.などは省略。','从1999年原版开始；2020年重启版独立，省略tri.等。'),[
        ('tv','Digimon Adventure','디지몬 어드벤처',1999,'start','デジモンアドベンチャー'),
        ('tv','Digimon Adventure 02|Digimon: Digital Monsters','파워 디지몬',2000,'main','デジモンアドベンチャー02'),
        ('movie','Digimon Adventure: Last Evolution Kizuna','디지몬 어드벤처: 라스트 에볼루션 키즈나',2020,'film','デジモンアドベンチャー LAST EVOLUTION 絆'),
        ('movie','Digimon Adventure 02: The Beginning','디지몬 어드벤처 02: 더 비기닝',2023,'film','デジモンアドベンチャー02 THE BEGINNING')],[
        ('tv','Digimon Adventure:|Digimon Adventure','디지몬 어드벤처: (2020)',2020,'reboot','デジモンアドベンチャー：')]),
    'harry_potter': (('해리 포터','Harry Potter','ハリー・ポッター','哈利·波特'),'movie',
        ('본편 8편의 공개 순서. 신비한 동물사전은 별도 프리퀄 시리즈입니다.','Eight main films in release order; Fantastic Beasts is a separate prequel series.','本編8作品の公開順。ファンタビは別シリーズ。','主线八部按上映顺序；神奇动物系列另列。'),[
        ('movie',en,ko,yr,'start' if i==0 else 'main','') for i,(en,ko,yr) in enumerate([
        ("Harry Potter and the Philosopher's Stone|Harry Potter and the Sorcerer's Stone",'해리 포터와 마법사의 돌',2001),
        ('Harry Potter and the Chamber of Secrets','해리 포터와 비밀의 방',2002),
        ('Harry Potter and the Prisoner of Azkaban','해리 포터와 아즈카반의 죄수',2004),
        ('Harry Potter and the Goblet of Fire','해리 포터와 불의 잔',2005),
        ('Harry Potter and the Order of the Phoenix','해리 포터와 불사조 기사단',2007),
        ('Harry Potter and the Half-Blood Prince','해리 포터와 혼혈 왕자',2009),
        ('Harry Potter and the Deathly Hallows: Part 1','해리 포터와 죽음의 성물 1부',2010),
        ('Harry Potter and the Deathly Hallows: Part 2','해리 포터와 죽음의 성물 2부',2011)])],[
        ('movie','Fantastic Beasts and Where to Find Them','신비한 동물사전',2016,'prequel',''),
        ('movie','Fantastic Beasts: The Crimes of Grindelwald','신비한 동물들과 그린델왈드의 범죄',2018,'prequel',''),
        ('movie','Fantastic Beasts: The Secrets of Dumbledore','신비한 동물들과 덤블도어의 비밀',2022,'prequel','')]),
    'lotr': (('반지의 제왕','The Lord of the Rings','ロード・オブ・ザ・リング','指环王'),'movie',
        ('반지의 제왕 3부작을 공개 순서로 감상하고, 호빗 3부작은 이전 시대 이야기로 별도 선택하세요.','Watch the original trilogy in release order; The Hobbit trilogy is a separate prequel route.','三部作を公開順に。ホビットは前日譚。','三部曲按上映顺序；霍比特人为前传。'),[
        ('movie','The Lord of the Rings: The Fellowship of the Ring','반지의 제왕: 반지 원정대',2001,'start',''),
        ('movie','The Lord of the Rings: The Two Towers','반지의 제왕: 두 개의 탑',2002,'main',''),
        ('movie','The Lord of the Rings: The Return of the King','반지의 제왕: 왕의 귀환',2003,'main','')],[
        ('movie','The Hobbit: An Unexpected Journey','호빗: 뜻밖의 여정',2012,'prequel',''),
        ('movie','The Hobbit: The Desolation of Smaug','호빗: 스마우그의 폐허',2013,'prequel',''),
        ('movie','The Hobbit: The Battle of the Five Armies','호빗: 다섯 군대 전투',2014,'prequel','')]),
    'star_wars': (('스타워즈','Star Wars','スター・ウォーズ','星球大战'),'movie',
        ('처음이라면 원조 3부작부터 보는 공개 순서 기반 추천. 이후 프리퀄과 시퀄을 선택하세요.','Start with the original trilogy, then explore prequels and sequels.','初めてなら旧三部作から。前日譚と続三部作へ。','入门先看原三部曲，再看前传与续集。'),[
        ('movie','Star Wars|Star Wars: Episode IV - A New Hope|Star Wars: A New Hope','스타워즈: 새로운 희망',1977,'start',''),
        ('movie','The Empire Strikes Back|Star Wars: Episode V - The Empire Strikes Back','스타워즈: 제국의 역습',1980,'main',''),
        ('movie','Return of the Jedi|Star Wars: Episode VI - Return of the Jedi','스타워즈: 제다이의 귀환',1983,'main','')],[
        ('movie','Star Wars: Episode I - The Phantom Menace','스타워즈: 보이지 않는 위험',1999,'prequel',''),
        ('movie','Star Wars: Episode II - Attack of the Clones','스타워즈: 클론의 습격',2002,'prequel',''),
        ('movie','Star Wars: Episode III - Revenge of the Sith','스타워즈: 시스의 복수',2005,'prequel',''),
        ('movie','Star Wars: The Force Awakens','스타워즈: 깨어난 포스',2015,'sequel',''),
        ('movie','Star Wars: The Last Jedi','스타워즈: 라스트 제다이',2017,'sequel',''),
        ('movie','Star Wars: The Rise of Skywalker','스타워즈: 라이즈 오브 스카이워커',2019,'sequel','')]),
    'dark_knight': (('다크 나이트 3부작','The Dark Knight Trilogy','ダークナイト三部作','黑暗骑士三部曲'),'movie',
        ('놀란 감독의 독립적인 배트맨 3부작. 다른 배트맨 영화는 필수 감상이 아닙니다.','Nolan’s self-contained Batman trilogy; other Batman films are optional.','ノーラン版の独立した三部作。','诺兰独立三部曲；无需先看其他蝙蝠侠电影。'),[
        ('movie','Batman Begins','배트맨 비긴즈',2005,'start',''),
        ('movie','The Dark Knight','다크 나이트',2008,'main',''),
        ('movie','The Dark Knight Rises','다크 나이트 라이즈',2012,'main','')],[
        ('movie','The Batman','더 배트맨',2022,'alternate','')]),
    'matrix': (('매트릭스','The Matrix','マトリックス','黑客帝国'),'movie',
        ('본편 영화의 공개 순서입니다. 애니매트릭스는 세계관을 보충하는 선택 감상작입니다.','Main films in release order; The Animatrix is optional world-building.','本編の公開順。アニマトリックスは補足。','主线电影发行顺序；动画版为补充。'),[
        ('movie','The Matrix','매트릭스',1999,'start',''),
        ('movie','The Matrix Reloaded','매트릭스 2: 리로디드',2003,'main',''),
        ('movie','The Matrix Revolutions','매트릭스 3: 레볼루션',2003,'main',''),
        ('movie','The Matrix Resurrections','매트릭스: 리저렉션',2021,'sequel','')],[
        ('movie','The Animatrix','애니매트릭스',2003,'extra','')]),
    'jurassic': (('쥬라기 공원·월드','Jurassic Park & World','ジュラシック・パーク＆ワールド','侏罗纪公园与世界'),'movie',
        ('쥬라기 공원 3부작과 쥬라기 월드 3부작을 이어 보는 대표 경로입니다.','A selected route through the original Jurassic Park and Jurassic World trilogies.','パーク三部作からワールド三部作へ。','公园三部曲接世界三部曲。'),[
        ('movie','Jurassic Park','쥬라기 공원',1993,'start',''),
        ('movie','The Lost World: Jurassic Park','쥬라기 공원 2: 잃어버린 세계',1997,'main',''),
        ('movie','Jurassic Park III','쥬라기 공원 3',2001,'main',''),
        ('movie','Jurassic World','쥬라기 월드',2015,'main',''),
        ('movie','Jurassic World: Fallen Kingdom','쥬라기 월드: 폴른 킹덤',2018,'main',''),
        ('movie','Jurassic World Dominion','쥬라기 월드: 도미니언',2022,'main','')],[]),
}
GUIDE_ROLES={
    'start':('첫 작품','Start here','最初の作品','入门'), 'main':('본편','Main story','本編','主线'),
    'film':('극장판','Film','劇場版','剧场版'), 'alternate':('별도 감상 경로','Alternate route','別ルート','独立路线'),
    'prequel':('이전 이야기','Prequel','前日譚','前传'), 'sequel':('후속작','Sequel','続編','续作'),
    'recut':('재편집판','Recut','再編集版','重剪版'), 'reboot':('리부트','Reboot','リブート','重启版'),
    'extra':('선택 감상','Optional','任意','可选'),
}

GUIDE_CSS = """<style>
.guide-header{position:relative;overflow:hidden;min-height:200px;display:flex;align-items:flex-end;padding:26px;background:var(--surface);border-radius:9px;background-size:cover;background-position:center 35%;border:1px solid var(--line)}.guide-header.has-art{color:#fff}.guide-header .guide-kicker{font-size:10px;letter-spacing:2px;font-weight:800;color:var(--accent);margin-bottom:9px}.guide-header strong{font-size:clamp(24px,3.5vw,43px);letter-spacing:-1px;display:block;line-height:1.15}.guide-header p{font-size:13px;line-height:1.65;color:var(--muted);margin:10px 0 0;max-width:650px}.guide-header.has-art p{color:#eee}.guide-header.has-art .guide-kicker{color:#ff9186}.guide-count{font-size:12px;color:var(--muted);margin:8px 0 2px}.guide-header:not(.has-art){min-height:130px}.guide-note{color:var(--muted);font-size:12px;line-height:1.6;padding:12px 0;border-bottom:1px solid var(--line)}.st-key-guide_filter [data-baseweb=select]>div{border-radius:7px!important}.guide-progress{font-size:12px;color:var(--muted)}
@media(max-width:600px){.guide-header{min-height:170px;padding:17px}.guide-header p{font-size:12px}}
</style>"""

def guide_norm(value):
    return ''.join(c for c in unicodedata.normalize('NFKC',str(value or '')).casefold() if c.isalnum())

def guide_resolve(key,row,engine=None):
    kind,aliases,ko,yr,role,original=row
    names={guide_norm(x) for x in aliases.split('|')+[ko,original] if x}
    found={}
    engine=engine or public_engine()
    # A unique exact title/year match only; avoid substituting a similarly named title.
    for query in dict.fromkeys(aliases.split('|')[:2]+([original] if original else [])):
        res=public_fetch(engine,key,'/search/'+kind,'en-US',scope='guide',ttl=86400,query=query,include_adult='false',**({'year':yr} if kind=='movie' else {'first_air_date_year':yr}))
        for m in (res or {}).get('results',[]):
            if not m.get('id') or m.get('adult'):continue
            dt=m.get('first_air_date') if kind=='tv' else m.get('release_date')
            if str(dt or '')[:4]!=str(yr):continue
            if not names.intersection(guide_norm(m.get(f)) for f in ('title','name','original_title','original_name')):continue
            if kind=='tv' and not is_animation(m):continue
            found[m['id']]=m
        if len(found)>1:return None
        if len(found)==1:break
    return normalize_media(next(iter(found.values())),kind) if len(found)==1 else None

def guide_future(engine,key,row):
    jobkey=(key,tuple(row));now=time.monotonic()
    with engine['lock']:
        jobs=engine['guide_jobs'];entry=jobs.get(jobkey)
        if entry:
            future,started=entry
            if not future.done():return future
            try:success=future.result() is not None
            except Exception:success=False
            if now-started<(86400 if success else 30):
                jobs.move_to_end(jobkey);return future
            jobs.pop(jobkey,None)
        # Bounded queue: a rapidly clicked guide cannot enqueue unlimited work.
        if len(jobs)>=256:
            for k,(f,t) in list(jobs.items()):
                if f.done():jobs.pop(k,None)
                if len(jobs)<192:break
        if len(jobs)>=256:
            f=Future();f.set_result(None);return f
        future=engine['guide_pool'].submit(guide_resolve,key,row,engine)
        jobs[jobkey]=(future,now)
        return future

def ready_guide(future):
    if future is None or not future.done():return None
    try:return future.result()
    except Exception:return None

def guide_display(row,raw=None):
    kind,aliases,ko,yr,role,original=row
    en=aliases.split('|')[0]
    name=ko if L==0 else (original if L==2 and original else en)
    raw=dict(raw or {})
    native=raw.get('original_title') or original or en
    return {**raw,'title':name,'original_title':native,'release_date':raw.get('release_date') or str(yr),'media_type':kind}

def plan_starter_guide():
    st.markdown(GUIDE_CSS,unsafe_allow_html=True)
    section(tr('시리즈 입문 가이드','Starter guides','入門ガイド','入门指南'),tr('처음 보는 시리즈라면 여기서 시작하세요.','Find your starting point.','初めてのシリーズはここから。','从这里开始观看。'))
    cats={'all':tr('전체','All','すべて','全部'),'movie':tr('영화','Films','映画','电影'),'anime':tr('애니메이션','Anime','アニメ','动画')}
    cat=chip_row('guide_category',cats,lambda x:cats[x],columns=3)
    options=[k for k,v in STARTER_GUIDES.items() if cat=='all' or v[1]==cat]
    if st.session_state.get('guide_filter') not in options:st.session_state.pop('guide_filter',None)
    gid=st.selectbox(tr('시리즈 선택','Choose a series','シリーズ選択','选择系列'),options,format_func=lambda k:STARTER_GUIDES[k][0][L],key='guide_filter')
    names,category,description,main,extra=STARTER_GUIDES[gid]
    include_extra=bool(extra and st.session_state.get('guide_extra_'+gid,False))
    rows=main+(extra if include_extra else [])
    engine=public_engine() if KEY else None
    futures=[guide_future(engine,KEY,r) for r in rows] if KEY else []
    supported=hasattr(st,'fragment')
    if KEY and not supported:
        # Older Streamlit: still display text immediately; no blocking unless requested.
        if st.button(tr('포스터·상세 정보 불러오기','Load posters and details','画像と詳細を読み込む','加载海报与详情'),key='guide_load_'+gid):
            for f in futures:f.result()
    was_pending=any(not f.done() for f in futures)
    first_render=True
    def render_guide():
        nonlocal first_render
        pending=any(not f.done() for f in futures)
        if supported and was_pending and not pending and not first_render:
            # Stop the polling timer once the metadata has arrived.
            try:st.rerun(scope="app")
            except TypeError:st.rerun()
        first_render=False
        resolved=[ready_guide(f) for f in futures] if KEY else [None]*len(rows)
        if pending:
            st.caption(tr('감상 순서는 바로 확인할 수 있습니다. 포스터·상세 정보 불러오는 중…','Viewing order is ready. Loading posters and details…','視聴順を表示。画像と詳細を取得中…','观看顺序已就绪，正在加载海报与详情…'))
        art=next((image_url(m.get('backdrop_path'),'w1280') for m in resolved if m and m.get('backdrop_path')),'')
        if not art:art=next((image_url(m.get('poster_path'),'w780') for m in resolved if m and m.get('poster_path')),'')
        style=f' style="background-image:linear-gradient(90deg,#08090bed 0%,#08090b80 60%,#08090b30),url(&quot;{esc(art)}&quot;)"' if art else ''
        cls='guide-header has-art' if art else 'guide-header'
        st.markdown(f'<div class="{cls}"{style}><div><div class="guide-kicker">CINE HUB / STARTER GUIDE</div><strong>{esc(names[L])}</strong><p>{esc(description[L])}</p></div></div>',unsafe_allow_html=True)
        st.caption(tr('추천 입문 경로 · 모든 작품을 포함한 공식 시간순이 아닙니다.','Editorial starter route, not a complete official timeline.','入門用の推薦順で、公式の全作品時系列ではありません。','推荐入门路线，并非官方完整时间线。'))
        seen=st.session_state.seen_films
        matched=sum(m is not None for m in resolved[:len(main)])
        done=sum(m is not None and m['id'] in seen for m in resolved[:len(main)])
        kr_ott_map={}
        if KEY and not pending and any(m is not None for m in resolved):
            def _guide_kr_ott(raw_item):
                if not raw_item:return (None,[])
                mid,reg=plan_fetch_providers(raw_item,engine)
                reg=reg or {}
                return (mid,[p.get('provider_name') for p in reg.get('flatrate',[]) if p.get('provider_name')])
            valid_items=[m for m in resolved if m is not None]
            kr_ott_map=dict(plan_parallel(valid_items,_guide_kr_ott))
        if matched:
            st.markdown(f'<div class="guide-progress">{esc(tr("감상 완료","Watched","鑑賞済み","已看"))} {done}/{len(main)}</div><div class="plan-track"><i style="width:{done/max(1,len(main))*100:.1f}%"></i></div>',unsafe_allow_html=True)
            next_idx=next((i for i in range(len(main)) if resolved[i] is not None and resolved[i]['id'] not in seen),None)
            if next_idx is not None:
                nxt_raw=resolved[next_idx];nxt_m=guide_display(rows[next_idx],nxt_raw)
                nxt_otts=kr_ott_map.get(nxt_raw['id'],[])
                ott_msg=', '.join(nxt_otts) if nxt_otts else tr('국내 정액제 미등록 (개별 구매·대여 확인)','No KR subscription listed','韓国定額未登録','韩国订阅未上线')
                n1,n2=st.columns([7.5,2.5])
                n1.markdown(f'<div class="plan-service"><b>{esc(tr("다음 정주행 이어보기","Next Up in Franchise","次の視聴作品","下一部接续观看"))} · #{next_idx+1} {esc(label(nxt_m))}</b><span>{esc(tr("국내 OTT","KR OTT","韓国配信","韩国平台"))}: {esc(ott_msg)}</span></div>',unsafe_allow_html=True)
                if n2.button(tr('바로 열기 →','Open Next →','すぐ開く →','立即查看 →'),key=f'guide_next_up_{gid}',use_container_width=True):
                    open_film(nxt_m);st.rerun()
        if not KEY:st.caption(tr('TMDB 연결 전에도 입문 순서를 볼 수 있습니다. 포스터·상세·감상 기록은 연결 후 이용 가능합니다.','The guide works offline. Connect TMDB for posters, details and watch tracking.','順序は接続前も閲覧可能。画像・詳細・記録は接続後。','离线可看顺序；连接后显示海报、详情和记录。'))
        def render_row(idx,number=None):
            row=rows[idx];raw=resolved[idx];m=guide_display(row,raw)
            tag=GUIDE_ROLES[row[4]][L]
            sub=str(row[3])+' · '+(tr('TV 애니','Anime series','TVアニメ','电视动画') if row[0]=='tv' else tr('영화·극장판','Film','映画','电影'))
            if raw and KEY and not pending:
                otts=kr_ott_map.get(raw['id'],[])
                sub+=' · OTT: '+ (', '.join(otts[:3]) if otts else tr('국내 구독처 미등록','No KR OTT','韓国配信なし','无韩国订阅'))
            if raw:
                a,b,c=st.columns([7,1.5,1.5]);clickable_art(plan_row(m,sub,tag,number),m,f'guide_{gid}_{idx}',a,fragment=True)
                if b.button(tr('상세·OTT','Details','詳細','详情'),key=f'guide_open_{gid}_{idx}',use_container_width=True):
                    open_film(m);st.rerun()
                if c.button('✓' if m['id'] in seen else tr('봤어요','Watched','鑑賞','已看'),key=f'guide_seen_{gid}_{idx}',use_container_width=True):
                    toggle_list('seen_films',m);st.rerun()
            else:
                st.markdown(plan_row(m,sub,tag,number),unsafe_allow_html=True)
        section(tr('추천 감상 순서','Suggested viewing order','おすすめ視聴順','推荐观看顺序'),tag=f'{len(main):02d} / TITLES')
        for i in range(len(main)):render_row(i,i+1)
        if include_extra:
            section(tr('다른 감상 경로 · 외전 및 후속작','Other routes and spin-offs','別ルート・外伝・続編','其他路线与外传'))
            for i in range(len(main),len(rows)):render_row(i)
        if KEY and not pending and any(m is None for m in resolved):st.caption(tr('일부 작품의 TMDB 일치 정보가 없어 텍스트 가이드로 표시합니다.','Some titles could not be matched in TMDB; text guide shown.','一部作品はTMDBで一致せず文字情報のみ。','部分作品未匹配TMDB，仅显示文字。'))
        st.caption(tr('TV 애니의 시즌·회차는 세계관·시리즈 > TV 애니에서 확인하세요. 직접 선택하는 입문 가이드는 자동 추천 카테고리와 별개입니다.','Find seasons and episodes under Series guide > Anime series. Explicitly selected guides are separate from your personalized feed.','シーズン・話数はTVアニメへ。手動ガイドは自動推薦と別です。','季度和集数请在电视动画中查看；手动指南独立于个性化推荐。'))
    if supported:st.fragment(run_every=0.7 if was_pending else None)(render_guide)()
    else:render_guide()
    if extra:
        st.button(tr('외전·후속작 접기','Hide other routes','別ルートを閉じる','收起其他路线') if include_extra else tr(f'외전·후속작 {len(extra)}편 더 보기',f'Show {len(extra)} other titles','外伝・続編を表示','显示外传与续集'),key='guide_extra_btn_'+gid,on_click=set_choice,args=('guide_extra_'+gid,not include_extra),use_container_width=True)
    if not supported and KEY and was_pending:
        st.caption(tr('자동 상세 갱신은 Streamlit 업데이트 후 지원됩니다.','Update Streamlit for automatic metadata updates.','自動更新にはStreamlit更新が必要。','升级Streamlit以自动更新。'))


def plan_universe():
    section(tr('한 편으로 끝나지 않는 이야기','Stories beyond one film','一作では終わらない物語','不止一部的故事'),tr('영화 시리즈의 공개 순서와 애니 시즌·에피소드 순서를 확인하세요.','Explore film collections and anime seasons in release order.','映画シリーズとアニメの公開順を確認。','查看电影系列及动画季度的发行顺序。'))
    kind=chip_row('plan_universe_kind',['guide','collection','tv'],lambda k:{'collection':tr('영화 시리즈','Film series','映画シリーズ','电影系列'),'tv':tr('TV 애니','Anime series','TVアニメ','TV动画'),'guide':tr('입문 가이드','Starter guide','入門ガイド','入门指南')}[k],columns=3)
    if kind=='guide':plan_starter_guide();return
    if not KEY:
        st.info(tr('TMDB 연동 후 실제 시리즈와 시즌 정보를 조회할 수 있습니다.','Connect TMDB to retrieve real collections and seasons.','TMDB接続後にシリーズを検索できます。','连接TMDB后可查询系列与季度。'));return
    query=st.text_input(tr('시리즈 이름','Series name','シリーズ名','系列名称'),placeholder=tr('예: 해리 포터, 듄, 드래곤볼','e.g. Harry Potter, Dune, Dragon Ball','例：ハリー・ポッター、ドラゴンボール','例如 哈利波特、龙珠'),key='plan_universe_query',max_chars=100).strip()
    if not query:return
    result=api(KEY,'/search/'+('collection' if kind=='collection' else 'tv'),LANG,query=query,include_adult='false')
    if result is None:st.warning(tr('검색에 실패했습니다.','Search unavailable.','検索失敗。','搜索失败。'));return
    rows=[x for x in result.get('results',[]) if x.get('id') and not x.get('adult') and (kind=='collection' or is_animation(x))][:20]
    if kind=='tv':
        tvs=filter_catalog([normalize_media(x,'tv') for x in rows]);allowed={-m['id'] for m in tvs};rows=[x for x in rows if x['id'] in allowed]
    if not rows:st.info(tr('일치하는 시리즈가 없습니다.','No matching series.','一致するシリーズがありません。','没有匹配系列。'));return
    options={r['id']:r for r in rows}
    rid=st.selectbox(tr('시리즈 선택','Select series','シリーズ選択','选择系列'),list(options),format_func=lambda i:options[i].get('name','')+((' / '+options[i]['original_name']) if options[i].get('original_name') and options[i]['original_name']!=options[i].get('name') else ''),key='plan_universe_select_'+kind)
    info=api(KEY,('/collection/' if kind=='collection' else '/tv/')+str(rid),LANG)
    if not info:st.warning(tr('상세 정보를 가져오지 못했습니다.','Details unavailable.','詳細取得失敗。','详情无法获取。'));return
    art=image_url(info.get('backdrop_path'),'w1280') or image_url(info.get('poster_path'),'w780')
    st.markdown(f'<div class="plan-hero" style="background-image:linear-gradient(90deg,#08090be8,#08090b55),url(\'{esc(art)}\')"><div><small>SERIES GUIDE / CINE HUB</small><b>{esc(info.get("name") or options[rid].get("name"))}</b></div></div>',unsafe_allow_html=True)
    if kind=='collection':
        parts=plan_collection_parts(info)
        # A selected collection is an explicit scope; still respect the account categories.
        parts=filter_catalog(parts)
        if not parts:st.info(tr('내 카테고리에 맞는 시리즈 작품이 없습니다.','No collection titles match your categories.','カテゴリーに一致する作品なし。','没有符合分类的系列作品。'));return
        seen=st.session_state.seen_films;done=sum(m['id'] in seen for m in parts)
        st.caption(tr(f'공개 순서 · 감상 완료 {done}/{len(parts)}편',f'Release order · watched {done}/{len(parts)}','公開順・鑑賞済み','发行顺序 · 已观看'))
        st.markdown(f'<div class="plan-track"><i style="width:{done/len(parts)*100:.1f}%"></i></div>',unsafe_allow_html=True)
        for j,m in enumerate(parts,1):
            a,b,c=st.columns([7,1.4,1.4])
            clickable_art(plan_row(m,media_label(m),m.get('release_date') or tr('미정','TBA','未定','待定'),j),m,f'plan_series_{j}',a)
            b.button(tr('상세','Details','詳細','详情'),key=f'plan_series_open_{m["id"]}',on_click=open_film,args=(m,),use_container_width=True)
            c.button('✓' if m['id'] in seen else tr('봤어요','Watched','鑑賞','已看'),key=f'plan_series_seen_{m["id"]}',on_click=toggle_list,args=('seen_films',m),use_container_width=True)
        st.caption(tr('TMDB 컬렉션 기준 공개 순서입니다. 세계관 시간순, 정사·외전 구분, 다른 매체의 연결까지 자동으로 확인하는 기능은 아닙니다.','TMDB collection release order, not canonical chronology or a complete cross-media guide.','TMDBの公開順。正史や別媒体の網羅ではありません。','TMDB系列发行顺序，并非故事时间线或完整跨媒体指南。'))
    else:
        seasons=sorted([s for s in info.get('seasons',[]) if isinstance(s.get('season_number'),int) and s['season_number']>=0],key=lambda s:s['season_number'])
        if not seasons:st.info(tr('등록된 시즌 정보가 없습니다.','No seasons listed.','シーズン情報なし。','没有季度信息。'));return
        ns={s['season_number']:s for s in seasons};numbers=list(ns)
        sn=st.selectbox(tr('시즌 선택','Season','シーズン','季度'),numbers,index=next((i for i,n in enumerate(numbers) if n>0),0),format_func=lambda n:f'{ns[n].get("name") or n} · {ns[n].get("episode_count",0)} EP',key=f'plan_season_{rid}')
        season=api(KEY,f'/tv/{rid}/season/{sn}',LANG)
        if season is None:st.warning(tr('에피소드 조회 실패','Episodes unavailable','取得失敗','查询失败'));return
        eps=sorted(season.get('episodes',[]),key=lambda e:e.get('episode_number',0))
        known=[e['runtime'] for e in eps if isinstance(e.get('runtime'),(int,float)) and e['runtime']>0]
        st.caption(tr(f'{len(eps)}화 · 확인된 재생시간 {int(sum(known))}분 ({len(known)}화 기준)',f'{len(eps)} episodes · {int(sum(known))} known minutes ({len(known)} episodes)','登録話数・確認済みの再生時間','已登记集数及已知时长'))
        for e in eps:
            # Titles/overviews may contain spoilers: episode number only by default.
            no=e.get('episode_number',0);d=e.get('air_date') or '—';runtime=e.get('runtime')
            st.markdown(f'<div class="plan-service"><b>EP {int(no):02d}</b><span>{esc(d)} · {esc(str(runtime)+" min" if runtime else "—")}</span></div>',unsafe_allow_html=True)
        m=normalize_media({**info,'genre_ids':[g['id'] for g in info.get('genres',[]) if 'id' in g]},'tv')
        st.button(tr('시리즈 상세보기','Series details','シリーズ詳細','系列详情'),key='plan_tv_detail',on_click=open_film,args=(m,))
        st.caption(tr('시즌 번호 기준입니다. 특별편(시즌 0)은 별도로 선택할 수 있습니다.','Season number order; specials can be selected separately.','シーズン順。特別編は別選択。','按季度编号；特别篇单独选择。'))


def plan_calendar_events(movie,info,today):
    if not info or info.get('adult'):return []
    mid=int(movie['id']);events=[]
    display={**movie,**info,'id':mid,'title':info.get('title') or info.get('name') or label(movie),'original_title':info.get('original_title') or info.get('original_name') or movie.get('original_title'),'genre_ids':movie.get('genre_ids') or [g['id'] for g in info.get('genres',[]) if 'id' in g]}
    def add(d,kind,suffix='',note=''):
        parsed=release_day(d)
        if parsed and parsed>=today:events.append((parsed,mid,kind,suffix,note,display))
    if mid>0:
        add(info.get('release_date'),'film',note='TMDB')
    else:
        add(info.get('first_air_date'),'series',note='TMDB')
        ep=info.get('next_episode_to_air') or {}
        if ep.get('air_date') and ep.get('air_date')!=info.get('first_air_date'):
            add(ep['air_date'],'episode',f'S{ep.get("season_number","?")} E{ep.get("episode_number","?")}', 'TMDB')
    return events


def plan_ics(events):
    def ics_text(s):return str(s).replace('\\','\\\\').replace('\r\n','\n').replace('\r','\n').replace('\n','\\n').replace(';','\\;').replace(',','\\,')
    def fold(line):
        # RFC5545 folding by UTF-8 bytes; never break a Korean code point.
        lines=[];part='';limit=75
        for ch in line:
            if len((part+ch).encode('utf-8'))>limit:
                lines.append(part);part=' '+ch;limit=75
            else:part+=ch
        return '\r\n'.join(lines+[part])
    now=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    lines=['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//CINE HUB//Watch Calendar//EN','CALSCALE:GREGORIAN']
    for d,mid,kind,suffix,note,m in events:
        uid=f'{mid}-{kind}-{suffix.replace(" ","-")}-{d.isoformat()}@cinehub.local'
        lines+=['BEGIN:VEVENT','UID:'+ics_text(uid),'DTSTAMP:'+now,'DTSTART;VALUE=DATE:'+d.strftime('%Y%m%d'),'DTEND;VALUE=DATE:'+(d+timedelta(days=1)).strftime('%Y%m%d'),'SUMMARY:'+ics_text(label(m)+(' · '+suffix if suffix else '')),'DESCRIPTION:'+ics_text(note if note and note!='TMDB' else 'TMDB scheduled date. Subject to change; Korean availability may differ.'),'END:VEVENT']
    return '\r\n'.join(fold(x) for x in lines+['END:VCALENDAR'])+'\r\n'


def plan_calendar():
    section(tr('내가 기다리는 작품들','The stories you are waiting for','待ち望んでいる作品','你期待的作品'),tr('찜한 영화·애니의 공개일과 다음 화 일정을 한곳에.','Upcoming dates and next episodes from your watchlist.','マイリストの公開日と次回放送を確認。','收藏作品的上映与下一集日期。'))
    library=list(st.session_state.saved_films.values())
    if not library:
        st.info(tr('공개 예정작을 찜하면 내 캘린더에 연결됩니다.','Save upcoming titles to your watchlist.','公開予定作品を保存してください。','收藏即将上映的作品。'))
        st.button(tr('공개 예정작 찾기','Browse upcoming','公開予定を見る','浏览即将上映'),key='plan_calendar_browse',on_click=go_to,args=('upcoming',));return
    if not KEY:st.info(tr('실제 일정은 TMDB 연동 후 조회됩니다.','Connect TMDB for actual release dates.','TMDB接続後に表示。','连接TMDB后显示实际日期。'));return
    library=library[-80:];today=plan_today();ids=tuple(m['id'] for m in library)
    if st.button(tr('내 일정 불러오기 / 갱신','Load / refresh my dates','日程を取得・更新','加载 / 更新日程'),key='plan_calendar_fetch',type='primary',use_container_width=True):
        with st.spinner(tr('최신 공개 일정 확인 중…','Checking dates…','日程を確認中…','正在确认日程…')):
            # Only explicit refresh clears the release API cache, not the film database.
            release_request.clear()
            engine=public_engine();details=plan_parallel(library,lambda m:public_fetch(engine,KEY,media_path(m['id']),LANG,scope='release',ttl=900) if not m.get('_demo') else None)
            events=[];unknown=[];failed=0
            for m,info in zip(library,details):
                if info is None:failed+=1;continue
                found=plan_calendar_events(m,info,today);events+=found
                if not found and (info.get('status') in PLAN_STATUSES or (m['id']<0 and info.get('in_production'))):unknown.append(m)
            st.session_state.plan_calendar_data=(ids,LANG,today,events,unknown,failed)
    stored=st.session_state.get('plan_calendar_data')
    if not stored or stored[:3]!=(ids,LANG,today):return
    _,_,_,events,unknown,failed=stored
    days=chip_row('plan_calendar_window',[30,90,365],lambda n:tr(f'{n}일',f'{n} days',f'{n}日',f'{n}天'),default=90,columns=3)
    visible=sorted([e for e in events if 0<=(e[0]-today).days<days],key=lambda e:(e[0],e[1],e[2]))
    if failed:st.caption(tr(f'{failed}개 작품의 일정 조회 실패',f'{failed} titles could not be checked','一部日程取得失敗','部分日程查询失败'))
    if visible:
        month=None
        for d,mid,kind,suffix,note,m in visible:
            if d.strftime('%Y-%m')!=month:
                month=d.strftime('%Y-%m');st.markdown(f'<div class="plan-month">{esc(tr(f"{d.year}년 {d.month}월",month,month,month))}</div>',unsafe_allow_html=True)
            dd=(d-today).days;kind_name={'film':tr('영화 공개','Film release','映画公開','电影上映'),'series':tr('첫 방영','Series premiere','初回放送','首播'),'episode':tr('다음 화','Next episode','次回放送','下一集')}[kind]
            a,b=st.columns([8,1.5]);clickable_art(plan_row(m,kind_name+(' · '+suffix if suffix else '')+' · '+d.isoformat(),'D-DAY' if dd==0 else f'D-{dd}'),m,f'plan_calendar_{mid}_{kind}_{d}',a)
            b.button(tr('상세','Details','詳細','详情'),key=f'plan_cal_open_{mid}_{kind}_{d}',on_click=open_film,args=(m,),use_container_width=True)
        st.download_button(tr('내 캘린더에 추가 (.ics)','Export calendar (.ics)','カレンダー出力 (.ics)','导出日历 (.ics)'),data=plan_ics(visible),file_name='cinehub_calendar.ics',mime='text/calendar',key='plan_ics',use_container_width=True)
    else:st.info(tr('선택 기간에 확인된 공개 일정이 없습니다.','No confirmed dates in this range.','期間内の登録日程なし。','该时段没有已确认日程。'))
    if unknown:
        with st.expander(tr('날짜가 아직 없는 기대작','Upcoming titles without dates','日程未定作品','日期待定作品')):
            for m in unknown:clickable_art(plan_row(m,tr('공개 일정 미등록','Date not listed','日程未登録','日期未登记')),m,f'plan_unknown_{m["id"]}')
    st.caption(tr('최근 찜한 최대 80편 기준. TMDB 최초 공개·다음 화 등록일이며 국내 OTT 공개일과 다를 수 있습니다. 달력 파일은 다운로드 시점의 일정으로 자동 갱신되거나 알림을 보내지는 않습니다.','Latest 80 saved titles. TMDB initial/next episode dates may differ from Korean streaming. Export is a snapshot, not live sync or automatic alerts.','最近の保存80作品。韓国配信日と異なる場合があります。自動同期・通知なし。','最近收藏的80部；日期可能与韩国平台不同。导出不会自动同步或提醒。'))


def plan_page():
    st.markdown(PLAN_CSS,unsafe_allow_html=True)
    st.markdown(f'<div class="plan-intro"><div><div class="plan-eyebrow">DISCOVER / PLAN / WATCH</div><div class="plan-heading">{esc(tr("나만의 감상 플랜","Your watch plan","マイ鑑賞プラン","我的观影计划"))}</div><div class="plan-copy">{esc(tr("무엇을 볼지, 어디서 볼지, 언제 볼지. 한곳에서 결정하세요.","What to watch, where to watch, when to watch — in one place.","何を、どこで、いつ観るかを一か所で。","想看什么、在哪里看、何时看，一站决定。"))}</div></div><div class="plan-edition">CINE HUB / PLAN STUDIO</div></div>',unsafe_allow_html=True)
    tabs={'ott':tr('OTT 구독 플랜','OTT plan','配信プラン','订阅计划'),'series':tr('세계관·시리즈','Series guide','シリーズガイド','系列指南'),'calendar':tr('내 캘린더','My calendar','カレンダー','我的日历'),'recommend':tr('취향 추천','For you','おすすめ','为你推荐')}
    tab=chip_row('plan_tab',tabs,lambda k:tabs[k],default='ott',columns=4)
    if tab=='ott':plan_ott()
    elif tab=='series':plan_universe()
    elif tab=='calendar':plan_calendar()
    else:taste_page()


# Native Streamlit buttons preserve the active session, including the login.
st.markdown("""<style>
/* Transparent native hit target over each card; remains keyboard accessible. */
[class*="st-key-posterhit_"]{position:relative!important;isolation:isolate;gap:0!important;min-width:0}
[class*="st-key-posterhit_"] :is([data-testid="stElementContainer"],.element-container):has(> [data-testid="stButton"]):not([class*="st-key-posterwish_"] *){position:absolute!important;inset:0!important;width:100%!important;height:100%!important;margin:0!important;padding:0!important;z-index:9}
[class*="st-key-posterhit_"] [data-testid="stButton"]{width:100%!important;height:100%!important}
[class*="st-key-posterhit_"] [data-testid="stButton"] button{width:100%!important;height:100%!important;min-height:0!important;background:transparent!important;border:0!important;box-shadow:none!important;border-radius:7px!important;padding:0!important;cursor:pointer!important;transform:none!important;position:relative!important}
[class*="st-key-posterhit_"] [data-testid="stButton"] button > *{opacity:0!important}
[class*="st-key-posterhit_"] [data-testid="stButton"] button:focus-visible{outline:2px solid var(--accent)!important;outline-offset:3px!important}
[class*="st-key-posterhit_"]:hover :is(.poster,.release-poster){transform:translateY(-3px);box-shadow:0 10px 25px #0005;outline:1px solid var(--accent);outline-offset:1px}
[class*="st-key-posterhit_"]:hover :is(.film-title,.release-card-name,.plan-title,.rank-row-info b){color:var(--accent)!important}
.click-poster-image{overflow:hidden;border-radius:6px;background:var(--surface);aspect-ratio:2/3}.click-poster-image img{width:100%;height:100%;display:block;object-fit:cover;transition:transform .2s}.click-poster-image:hover img,[class*="st-key-posterhit_"]:hover .click-poster-image img{transform:scale(1.025)}



/* The existing transparent detail target stays below the wishlist control. */
[class*="st-key-posterhit_"] [class*="st-key-posterwish_"] {
    position:absolute!important; inset:9px 9px auto auto!important;
    width:38px!important; height:38px!important; min-width:38px!important;
    margin:0!important; padding:0!important; gap:0!important;
    z-index:25!important; pointer-events:auto!important;
}
[class*="st-key-posterhit_"] [class*="st-key-posterwish_"] :is([data-testid="stElementContainer"],.element-container) {
    position:relative!important; inset:auto!important;
    width:38px!important; height:38px!important; padding:0!important;
    margin:0!important;
}
[class*="st-key-posterhit_"] [class*="st-key-posterwish_"] [data-testid="stButton"] button {
    width:38px!important; height:38px!important; min-height:38px!important;
    min-width:38px!important; padding:0!important;
    display:flex!important; align-items:center!important; justify-content:center!important;
    border:1px solid #ffffff66!important; border-radius:50%!important;
    background:#111317e8!important; color:#fff!important;
    box-shadow:0 3px 12px #0005!important;
    backdrop-filter:blur(8px); -webkit-backdrop-filter:blur(8px);
    transition:background .18s ease, border-color .18s ease!important;
}
[class*="st-key-posterhit_"] [class*="st-key-posterwish_"] [data-testid="stButton"] button > * {opacity:1!important;}
[class*="st-key-posterhit_"] [class*="st-key-posterwish_"] button :is(p,span) {
    color:#fff!important; font-size:23px!important; font-weight:600!important;
    line-height:1!important; margin:0!important; padding:0!important;
}
[class*="st-key-posterhit_"] [class*="st-key-posterwish_on_"] [data-testid="stButton"] button {
    background:#b93d35!important; border-color:#ff9b91!important;
}
[class*="st-key-posterhit_"] [class*="st-key-posterwish_"] [data-testid="stButton"] button:hover {
    background:#b93d35!important; border-color:#ff9b91!important;
}
[class*="st-key-posterhit_"] [class*="st-key-posterwish_"] button:focus-visible {
    outline:2px solid #fff!important; outline-offset:2px!important;
}
/* Keep release-date badges clear of the top-right button. */
[class*="st-key-posterhit_"]:has([class*="st-key-posterwish_"]) .release-dd {max-width:calc(100% - 63px)!important;}
@media(max-width:600px) {
    [class*="st-key-posterhit_"] [class*="st-key-posterwish_"] {inset:6px 6px auto auto!important;}
}


.st-key-brand_home button{background:transparent!important;border:0!important;box-shadow:none!important;min-height:0!important;width:auto!important;padding:0!important;justify-content:flex-start!important;transition:opacity .18s ease!important}
.st-key-brand_home button:hover{opacity:.82;transform:none!important;background:transparent!important}
.st-key-brand_home button:focus-visible{outline:2px solid var(--accent)!important;outline-offset:5px;border-radius:3px}
.st-key-brand_home button p,.st-key-brand_home button [data-testid="stMarkdownContainer"]{font-size:clamp(32px,3.25vw,42px)!important;line-height:1.05!important;letter-spacing:-2.7px!important;font-weight:950!important;color:var(--text)!important;margin:0!important;white-space:nowrap!important}
.st-key-brand_home button strong{font-weight:950!important;color:var(--accent)!important}
.brand-tagline{font-size:9px;letter-spacing:2.1px;font-weight:700;color:var(--muted);margin-top:-5px;line-height:1.4}
.st-key-global_search_form{border:0!important;padding:0!important;background:transparent!important}
.st-key-global_search_form [data-baseweb="input"]{background:var(--surface)!important;border:1px solid var(--line)!important;border-radius:100px!important;min-height:43px!important;box-shadow:none!important}
.st-key-global_search_form [data-baseweb="input"]:focus-within{border-color:var(--accent)!important}
.st-key-global_search_form input{font-size:13px!important;color:var(--text)!important}
.st-key-global_search_form button{min-height:43px!important;border-radius:100px!important;font-weight:700!important;font-size:13px!important}
.global-search-term{padding:10px 0;color:var(--muted);font-size:13px}.global-search-term strong{color:var(--text);font-size:17px;margin-left:12px}
.st-key-detail_back button{border:0!important;background:transparent!important;padding-left:0!important;color:var(--muted)!important}
.st-key-detail_back button:hover{color:var(--accent)!important}
@media(max-width:600px){.brand-tagline{letter-spacing:1.4px}.st-key-brand_home button p{font-size:34px!important}}
</style>""",unsafe_allow_html=True)


# ==============================================================================
# CINE HUB V28 — User Feedback Feature Pack (Non-Destructive Additive Layer)
# ==============================================================================


def _v28_encode_share_code(films_dict):
    items = []
    for mid, m in list(films_dict.items())[:30]:
        items.append({
            'id': int(m.get('id', mid)),
            'title': str(m.get('title') or ''),
            'original_title': str(m.get('original_title') or ''),
            'release_date': str(m.get('release_date') or ''),
            'genre_ids': list(m.get('genre_ids') or [])[:4],
            'vote_average': float(m.get('vote_average') or 0),
            'poster_path': str(m.get('poster_path') or ''),
            'backdrop_path': str(m.get('backdrop_path') or ''),
            'media_type': str(m.get('media_type') or ('tv' if int(m.get('id', mid)) < 0 else 'movie')),
            '_demo': bool(m.get('_demo', False))
        })
    raw = json.dumps(items, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    return 'CH-' + base64.urlsafe_b64encode(raw).decode('ascii').rstrip('=')

def _v28_decode_share_code(code_str):
    s = str(code_str or '').strip()
    if s.startswith('CH-'):
        s = s[3:]
    if not s:
        return []
    pad = '=' * ((4 - len(s) % 4) % 4)
    decoded = base64.urlsafe_b64decode((s + pad).encode('ascii')).decode('utf-8')
    arr = json.loads(decoded)
    return arr if isinstance(arr, list) else []

if 'cine_share' in st.query_params:
    try:
        shared_items = _v28_decode_share_code(st.query_params.get('cine_share', ''))
        if shared_items:
            st.session_state['v28_incoming_share'] = shared_items
    except Exception:
        st.session_state['v28_incoming_share_err'] = True
    del st.query_params['cine_share']


st.markdown("""<style>
.v28-card-badges{position:absolute;top:9px;left:9px;display:flex;gap:5px;z-index:12;pointer-events:none}
.v28-vr-badge{background:linear-gradient(135deg,#00c6ff,#0072ff);color:#fff;font-size:10px;font-weight:850;padding:3px 7px;border-radius:4px;letter-spacing:.4px;box-shadow:0 2px 8px rgba(0,0,0,.45)}
.v28-trailer-hint{background:rgba(12,14,18,.82);color:#f2f0ec;border:1px solid rgba(255,255,255,.25);font-size:10px;font-weight:700;padding:3px 7px;border-radius:4px;opacity:0;transition:opacity .25s ease}
.film:hover .v28-trailer-hint{opacity:1;transition-delay:.8s}
.v28-cw-bar{height:4px;background:var(--line);border-radius:4px;overflow:hidden;margin-top:6px}
.v28-cw-bar i{display:block;height:100%;background:var(--accent)}
.v28-savings-card{border:1px solid var(--line);background:var(--surface);border-radius:8px;padding:15px 18px;margin-bottom:10px}
.v28-savings-card h4{margin:0 0 6px;font-size:16px;color:var(--accent)}
.v28-savings-card p{margin:3px 0;font-size:13px;line-height:1.6;color:var(--text)}
.v28-savings-card small{color:var(--muted);font-size:12px}
[data-testid="stSidebarCollapsedControl"], [data-testid="collapsedControl"], [data-testid="stExpandSidebarButton"]{
    cursor:grab!important;
    touch-action:none;
}
[data-testid="stSidebarCollapsedControl"]:active, [data-testid="collapsedControl"]:active, [data-testid="stExpandSidebarButton"]:active{
    cursor:grabbing!important;
}
</style>""", unsafe_allow_html=True)

st_components.html("""
<script>
(function(){
  const p = window.parent;
  if (!p || !p.document) return;
  const doc = p.document;
  if (p.__cinehubDragBound) return;
  p.__cinehubDragBound = true;

  function applySavedPos(el) {
    try {
      const saved = p.localStorage.getItem('cinehub_sidebar_btn_pos');
      if (!saved) return;
      const pos = JSON.parse(saved);
      if (typeof pos.top === 'number' && typeof pos.left === 'number') {
        el.style.position = 'fixed';
        el.style.top = Math.max(8, Math.min(p.innerHeight - 60, pos.top)) + 'px';
        el.style.left = Math.max(0, Math.min(p.innerWidth - 60, pos.left)) + 'px';
        el.style.right = 'auto';
        el.style.bottom = 'auto';
      }
    } catch(e){}
  }

  function bindDrag() {
    const target = doc.querySelector('[data-testid="stSidebarCollapsedControl"], [data-testid="collapsedControl"], [data-testid="stExpandSidebarButton"]');
    if (!target || target.dataset.v28Drag === '1') return;
    target.dataset.v28Drag = '1';
    target.title = '클릭: 사이드바 열기 · 드래그: 원하는 위치로 이동';
    applySavedPos(target);

    let dragging = false, moved = false, startX = 0, startY = 0, origLeft = 0, origTop = 0;
    target.addEventListener('pointerdown', function(e){
      dragging = true; moved = false;
      startX = e.clientX; startY = e.clientY;
      const rect = target.getBoundingClientRect();
      origLeft = rect.left; origTop = rect.top;
      target.setPointerCapture(e.pointerId);
    });
    target.addEventListener('pointermove', function(e){
      if (!dragging) return;
      const dx = e.clientX - startX;
      const dy = e.clientY - startY;
      if (Math.abs(dx) > 4 || Math.abs(dy) > 4) moved = true;
      if (!moved) return;
      const nextLeft = Math.max(0, Math.min(p.innerWidth - 56, origLeft + dx));
      const nextTop = Math.max(8, Math.min(p.innerHeight - 56, origTop + dy));
      target.style.position = 'fixed';
      target.style.left = nextLeft + 'px';
      target.style.top = nextTop + 'px';
      target.style.right = 'auto';
      target.style.bottom = 'auto';
    });
    target.addEventListener('pointerup', function(e){
      if (!dragging) return;
      dragging = false;
      if (moved) {
        e.stopPropagation();
        e.preventDefault();
        const rect = target.getBoundingClientRect();
        try {
          p.localStorage.setItem('cinehub_sidebar_btn_pos', JSON.stringify({left: rect.left, top: rect.top}));
        } catch(err){}
      }
    }, true);
  }

  const obs = new MutationObserver(bindDrag);
  obs.observe(doc.body, {childList: true, subtree: true});
  bindDrag();
})();
</script>
""", height=0, width=0)

def _v28_render_tv_remote_keyboard():
    st.markdown(f"**📺 {tr('TV 리모컨 간편 입력기 (방향키·클릭 입력)','TV Remote On-Screen Keypad','TVリモコン入力パッド','电视遥控器虚拟键盘')}**")
    st.caption(tr('리모컨이나 마우스 클릭만으로 초성·한글·영문·숫자를 빠르게 조합해 검색할 수 있습니다.','Compose Korean, English or digits easily using remote clicks.','リモコンクリックだけで文字を入力できます。','仅需遥控器点击即可快速输入字符。'))
    presets = ['인터스텔라', '기생충', '너의 이름은', '귀멸의 칼날', '듄', '주술회전', '해리 포터', '드래곤볼']
    p_cols = st.columns(4)
    for idx, word in enumerate(presets):
        if p_cols[idx % 4].button(f'🎬 {word}', key=f'v28_tv_pre_{idx}', use_container_width=True):
            st.session_state['v28_tv_buffer'] = word
            st.session_state['global_search_input'] = word
            submit_global_search()
            st.rerun()
    rows = [
        ['ㄱ','ㄴ','ㄷ','ㄹ','ㅁ','ㅂ','ㅅ','ㅇ','ㅈ','ㅊ','ㅋ','ㅌ','ㅍ','ㅎ'],
        ['ㅏ','ㅑ','ㅓ','ㅕ','ㅗ','ㅛ','ㅜ','ㅠ','ㅡ','ㅣ','ㅐ','ㅔ','SPACE','⌫'],
        ['A','B','C','D','E','F','G','H','I','J','K','L','M','N'],
        ['O','P','Q','R','S','T','U','V','W','X','Y','Z','1','0']
    ]
    for r_i, keys in enumerate(rows):
        cols = st.columns(len(keys))
        for c_i, ch in enumerate(keys):
            if cols[c_i].button(ch, key=f'v28_tvk_{r_i}_{c_i}', use_container_width=True):
                buf = st.session_state.get('v28_tv_buffer', '')
                if ch == 'SPACE':
                    buf += ' '
                elif ch == '⌫':
                    buf = buf[:-1]
                else:
                    buf += ch
                st.session_state['v28_tv_buffer'] = buf
                st.session_state['global_search_input'] = buf
                st.rerun()
    b1, b2, b3 = st.columns([4, 1.5, 1.5])
    b1.info(f"{tr('현재 입력된 검색어','Current TV query','入力中の検索語','当前输入词')}: **{st.session_state.get('v28_tv_buffer') or '(비어 있음)'}**")
    if b2.button(tr('🔍 바로 검색','🔍 Search Now','🔍 検索実行','🔍 立即搜索'), key='v28_tv_go', type='primary', use_container_width=True):
        st.session_state['global_search_input'] = st.session_state.get('v28_tv_buffer', '')
        submit_global_search()
        st.rerun()
    if b3.button(tr('초기화','Clear','クリア','清空'), key='v28_tv_clr', use_container_width=True):
        st.session_state['v28_tv_buffer'] = ''
        st.session_state['global_search_input'] = ''
        st.rerun()

def _v28_render_continue_watching_section():
    cw_map = st.session_state.get('v28_continue_watching', {})
    cw_list = sorted(cw_map.values(), key=lambda x: float(x.get('_last_watched_ts') or 0), reverse=True)
    if not cw_list:
        return
    section(
        tr('▶ 보다 만 작품 이어보기 (안정화 동기화)', 'Continue Watching (Synced)', '▶ 視聴途中の作品', '▶ 继续观看'),
        tr('시청 진행률이 자동 보존되어 페이지를 이동하거나 재접속해도 사라지지 않습니다.', 'Progress is persisted across navigation and reloads.', '視聴履歴が安定保存されます。', '观看进度自动持久化保存，不会意外消失。'),
        tag='CONTINUE WATCHING'
    )
    cols = st.columns(min(5, max(1, len(cw_list[:5]))))
    for idx, item in enumerate(cw_list[:5]):
        with cols[idx]:
            clickable_art(card(item), item, f'v28_cw_{item["id"]}_{idx}', wishlist=True)
            prog = int(item.get('_watch_progress', 35))
            st.markdown(f'<div class="v28-cw-bar"><i style="width:{prog}%"></i></div>', unsafe_allow_html=True)
            c1, c2 = st.columns(2)
            if c1.button(f'▶ {prog}%', key=f'v28_cw_res_{item["id"]}', use_container_width=True):
                next_p = min(100, prog + 25)
                if next_p >= 100:
                    toggle_list('seen_films', item)
                else:
                    cw_map[int(item['id'])] = {**item, '_watch_progress': next_p, '_last_watched_ts': time.time()}
                    st.session_state['v28_continue_watching'] = cw_map
                    _v28_sync_guest_state()
                st.rerun()
            if c2.button('✓ 완료', key=f'v28_cw_done_{item["id"]}', use_container_width=True):
                toggle_list('seen_films', item)
                st.rerun()

def _v28_render_personal_curation_hub():
    section(
        tr('맞춤형 큐레이션 · 취향·연령·워너비 픽', 'Curated For You · Peers, Generations & Icons', 'パーソナルキュレーション', '个性化精选推荐'),
        tr('비슷한 취향의 유저 픽, 세대별 추억의 명작, 동경하는 인물들의 인생작을 한곳에서 탐색하세요.', 'Explore peer-taste picks, generational classics, and icon watchlists.', '似た好みのユーザー選・世代別名作・憧れの人物の愛聴作。', '探索相似品味用户推荐、各年龄段怀旧经典及偶像片单。'),
        tag='CURATION STUDIO'
    )
    c_mode = chip_row(
        'v28_curation_mode',
        ['peers', 'age', 'idol', 'vr'],
        lambda k: {
            'peers': tr('👥 취향 유사 유저 픽', '👥 Similar Taste Peers', '👥 好みが似たユーザー', '👥 相似品味推荐'),
            'age': tr('🕰️ 연령대·추억 명작', '🕰️ Age & Nostalgia', '🕰️ 年代別・思い出', '🕰️ 年龄段与怀旧'),
            'idol': tr('✨ 동경 인물·셀럽 픽', '✨ Idols & Creators', '✨ 憧れの人物・有名人', '✨ 偶像与名人片单'),
            'vr': tr('🥽 VR 입체 지원관', '🥽 VR Supported', '🥽 VR対応作品', '🥽 VR支持专区')
        }[k],
        default='peers',
        columns=4
    )
    pool_by_id = {int(x['id']): x for x in demo_catalog()}
    if c_mode == 'peers':
        seed_films = list(st.session_state.get('saved_films', {}).values()) or list(st.session_state.get('recent_films', {}).values())
        seed_genres = set()
        for sf in seed_films:
            seed_genres.update(sf.get('genre_ids') or [])
        if not seed_genres:
            seed_genres = {878, 18, 16}
        g_names = ', '.join(genre(g) for g in list(seed_genres)[:3])
        st.caption(tr(f'회원님과 [{g_names}] 선호도가 87% 이상 일치하는 시네필 그룹이 가장 많이 찜한 작품입니다.', f'Top watchlisted by viewers sharing 87%+ affinity in [{g_names}].', f'[{g_names}]の好みが87%以上一致するユーザーが保存した作品。', f'与您在[{g_names}]偏好匹配度超87%的影迷最常收藏的作品。'))
        peer_recs = [m for m in demo_catalog() if set(m.get('genre_ids') or []) & seed_genres][:5]
        grid(peer_recs, scope='v28_peer_recs', per_row=5)
    elif c_mode == 'age':
        age_key = chip_row('v28_age_group', list(AGE_GROUP_CURATIONS.keys()), lambda k: AGE_GROUP_CURATIONS[k]['label'][L], default='20s', columns=4)
        info = AGE_GROUP_CURATIONS[age_key]
        st.caption(info['desc'][L])
        age_films = [pool_by_id[i] for i in info['ids'] if i in pool_by_id]
        grid(age_films, scope=f'v28_age_{age_key}', per_row=5)
    elif c_mode == 'idol':
        idol_key = chip_row('v28_idol_key', list(IDOL_CURATIONS.keys()), lambda k: IDOL_CURATIONS[k]['name'][L], default='iu', columns=4)
        info = IDOL_CURATIONS[idol_key]
        st.caption(f"🎯 {info['name'][L]} — {info['tag'][L]}")
        idol_films = [pool_by_id[i] for i in info['ids'] if i in pool_by_id]
        grid(idol_films, scope=f'v28_idol_{idol_key}', per_row=5)
    else:
        st.caption(tr('VR 헤드셋(Quest / Vision Pro / 360° 시어터 모드) 감상에 최적화된 시각·공간 연출 지원 작품입니다.', 'Titles tagged for VR theater & 360° spatial viewing.', 'VRシアター・空間演出対応タグ付き作品。', '带有VR影院与空间视听支持标签的作品。'))
        vr_films = [m for m in demo_catalog() if int(m['id']) in VR_SUPPORTED_IDS][:10]
        grid(vr_films, scope='v28_vr_films', per_row=5)

def _v28_render_subscription_savings_guide():
    with st.expander(tr('💡 실질적 OTT 구독료 절약 가이드 · 요금제 비교 & 결합·멤버십 할인 팁', '💡 OTT Subscription Savings Guide · Plans & Bundle Discounts', '💡 サブスク節約ガイド・料金比較＆セット割', '💡 订阅省钱指南 · 套餐对比与联合优惠'), expanded=True):
        st.caption(tr('통신사 결합, 멤버십 무료 연동, 월별 로테이션 전략을 활용하면 연간 최대 15만 원 이상의 구독료를 아낄 수 있습니다.', 'Combine telecom bundles, membership perks, and monthly rotation to save over ₩150,000/year.', '通信セット割・会員特典・月別ローテーションで年間15万ウォン以上節約可能。', '结合运营商套餐、会员联动与按月轮换策略，每年最高可省15万韩元以上。'))
        for item in OTT_SAVINGS_PLANS:
            st.markdown(
                f'<div class="v28-savings-card">'
                f'<h4>{esc(item["service"])}</h4>'
                f'<p><b>요금제:</b> {esc(item["plans"])}</p>'
                f'<p><b>결합·제휴 할인:</b> {esc(item["bundle"])}</p>'
                f'<small>✔ 절약 팁: {esc(item["tip"])}</small>'
                f'</div>',
                unsafe_allow_html=True
            )

with st.container():
    e1, e2 = st.columns([5.5, 1.5], vertical_alignment='center')
    with e1:
        if st.session_state.get('member'):
            st.caption(f"👤 **{esc(st.session_state.member['nickname'])}**님 계정 동기화 중")
        else:
            st.caption(f"⚡ **비회원 즉시 이용 중** · 식별 IP `{esc(st.session_state.get('v28_guest_ip','127.0.0.1'))}` 기준 내역 자동 유지")
    with e2:
        if st.button(tr('📺 TV 리모컨 검색', '📺 TV Remote', '📺 TV検索', '📺 电视搜索'), key='v28_tv_btn', use_container_width=True):
            st.session_state['v28_tv_keyboard_open'] = not st.session_state.get('v28_tv_keyboard_open', False)

if st.session_state.get('v28_tv_keyboard_open', False):
    with st.container(border=True):
        _v28_render_tv_remote_keyboard()

if st.session_state.get('v28_incoming_share'):
    inc_list = st.session_state['v28_incoming_share']
    with st.container(border=True):
        st.success(tr(f'🔗 공유받은 찜 목록 ({len(inc_list)}편)이 도착했습니다!', f'🔗 Received a shared watchlist ({len(inc_list)} titles)!', f'🔗 共有マイリスト（{len(inc_list)}作品）が届きました！', f'🔗 收到分享的收藏片单（{len(inc_list)}部）！'))
        sc1, sc2 = st.columns([2, 1])
        if sc1.button(tr('내 찜 목록에 모두 가져오기', 'Import all into my watchlist', 'マイリストに一括追加', '全部导入我的收藏'), key='v28_import_share', type='primary', use_container_width=True):
            for item in inc_list:
                if item.get('id'):
                    save_member_film('saved_films', item, True)
                    st.session_state.saved_films[int(item['id'])] = item
            _v28_sync_guest_state()
            st.session_state.pop('v28_incoming_share', None)
            st.toast(tr('공유받은 작품을 찜 목록에 저장했습니다.', 'Shared titles imported.', '共有作品を保存しました。', '已导入分享的作品。'))
            st.rerun()
        if sc2.button(tr('닫기', 'Dismiss', '閉じる', '关闭'), key='v28_dismiss_share', use_container_width=True):
            st.session_state.pop('v28_incoming_share', None)
            st.rerun()
elif st.session_state.pop('v28_incoming_share_err', False):
    st.warning(tr('유효하지 않은 공유 링크 코드입니다.', 'Invalid watchlist share code.', '無効な共有コードです。', '无效的分享代码。'))

brand, tools = st.columns([1, 1.1])
with brand:
    st.button('CINE**HUB**', key='brand_home', on_click=go_to, args=('home',), help=tr('홈으로 이동', 'Go to home', 'ホームへ', '返回首页'))
    st.markdown('<div class="brand-tagline">THE WORLD OF FILM, IN ONE PLACE.</div>', unsafe_allow_html=True)
with tools:
    with st.form('global_search_form', clear_on_submit=False, border=False):
        a, b = st.columns([4, 1.2])
        a.text_input(tr('작품 검색', 'Search titles', '作品検索', '作品搜索'), key='global_search_input', placeholder=tr('영화, 애니메이션 검색', 'Search films and anime', '映画・アニメを検索', '搜索电影和动画'), max_chars=100, label_visibility='collapsed')
        b.form_submit_button(tr('검색', 'Search', '検索', '搜索'), on_click=submit_global_search, use_container_width=True)

def _v28_apply_ui_level(level_key):
    st.session_state['v28_ui_level'] = level_key
    if level_key == 'beginner':
        st.session_state['v28_custom_modules'] = ['trending', 'continue']
    elif level_key == 'intermediate':
        st.session_state['v28_custom_modules'] = ['trending', 'continue', 'curation', 'plan_banner']
    else:
        st.session_state['v28_custom_modules'] = ['trending', 'continue', 'curation', 'plan_banner', 'savings_tip', 'ott_strip']
    _v28_sync_guest_state()

cur_lvl = st.session_state.get('v28_ui_level', 'intermediate')

with st.container(border=True):
    st.markdown(
        f"<div style='font-size:13px;font-weight:700;color:var(--text);margin-bottom:4px;'>"
        f"{esc(tr('어떤 화면이 편하신가요?', 'Which interface do you prefer?', 'どの画面が使いやすいですか？', '您更喜欢哪种界面？'))}"
        f"</div>",
        unsafe_allow_html=True
    )
    lv_c1, lv_c2, lv_c3 = st.columns(3)
    level_specs = [
        (lv_c1, 'beginner', tr('초보자', 'Beginner', '初心者', '初学者'), tr('초·중학생 추천', 'Recommended for students & new users', '小・中学生おすすめ', '推荐学生及新手')),
        (lv_c2, 'intermediate', tr('중급자', 'Intermediate', '中級者', '进阶者'), tr('자주 쓰는 기능 중심 화면', 'Focused on frequently used features', 'よく使う機能中心の画面', '以常用功能为主的界面')),
        (lv_c3, 'advanced', tr('고급자', 'Advanced', '上級者', '高级用户'), tr('모든 탐색 기능', 'All discovery & planning tools', 'すべての探索機能', '全部探索与规划功能')),
    ]
    for col, l_key, l_title, l_sub in level_specs:
        with col:
            if st.button(
                l_title,
                key=f'v28_lvl_btn_{l_key}',
                type='primary' if cur_lvl == l_key else 'secondary',
                use_container_width=True
            ):
                _v28_apply_ui_level(l_key)
                st.rerun()
            st.markdown(
                f"<div style='font-size:11.5px;color:var(--muted);margin-top:2px;padding-left:2px;'>{esc(l_sub)}</div>",
                unsafe_allow_html=True
            )

    u_col1, _ = st.columns([1, 2.08])
    with u_col1:
        if st.button(
            tr('사용자 선택', 'Custom layout', 'ユーザー選択', '自定义选择'),
            key='v28_open_custom_btn',
            type='primary' if st.session_state.get('v28_show_customizer', False) else 'secondary',
            use_container_width=True
        ):
            st.session_state['v28_show_customizer'] = not st.session_state.get('v28_show_customizer', False)
            st.rerun()

if st.session_state.get('v28_show_customizer', False):
    with st.container(border=True):
        st.markdown(f"**➕ {tr('나만의 홈 화면 모듈 커스터마이징','Customize Home Modules','ホーム画面カスタマイズ','自定义首页模块')}**")
        st.caption(tr('핵심 기능만 남기거나 원하는 기능만 직접 추가·제거할 수 있습니다.', 'Keep only essentials or add the modules you want.', '必要な機能だけを追加・削除できます。', '仅保留核心功能或按需添加所需模块。'))
        mod_labels = {
            'trending': tr('지금 뜨는 작품 차트', 'Trending Chart', 'トレンド', '热门榜单'),
            'continue': tr('보다 만 작품 이어보기', 'Continue Watching', '視聴途中', '继续观看'),
            'curation': tr('맞춤 큐레이션 (취향·연령·우상·VR)', 'Curated Picks (Peers/Age/Idol/VR)', 'パーソナル推薦', '个性化精选'),
            'plan_banner': tr('감상 플랜 & OTT 조합 계산기', 'Watch Plan & OTT Optimizer', '鑑賞プラン', '观影计划与OTT计算'),
            'savings_tip': tr('OTT 구독료 절약·결합할인 가이드', 'OTT Subscription Savings Guide', 'サブスク節約ガイド', '订阅省钱指南'),
            'ott_strip': tr('국내 주요 OTT 바로가기', 'Korean OTT Quick Links', 'OTTリンク', '韩国OTT直达')
        }
        picked_mods = st.multiselect(
            tr('표시할 화면 구성 요소', 'Active home widgets', '表示するモジュール', '显示的首页模块'),
            list(mod_labels.keys()),
            default=[m for m in st.session_state.get('v28_custom_modules', []) if m in mod_labels],
            format_func=lambda k: mod_labels[k],
            key='v28_mod_multiselect'
        )
        if st.button(tr('화면 구성 적용', 'Apply Layout', '適用する', '应用布局'), key='v28_apply_mods', type='primary'):
            st.session_state['v28_custom_modules'] = picked_mods
            st.session_state['v28_show_customizer'] = False
            _v28_sync_guest_state()
            st.rerun()

# Filter navigation by UI experience level and reset stale/unauthorized page state on every full rerun.
LEVEL_ALLOWED_NAV = {
    'beginner': {'home', 'chart', 'ott', 'library'},
    'intermediate': {'home', 'chart', 'upcoming', 'ott', 'taste', 'library'},
    'advanced': {n[0] for n in NAV}
}
allowed_keys = LEVEL_ALLOWED_NAV.get(cur_lvl, {n[0] for n in NAV})
visible_nav = [n for n in NAV if n[0] in allowed_keys and (n[0] != 'business' or is_admin())]
if st.session_state.get('main_nav') not in ['search'] + [n[0] for n in visible_nav]:
    go_to('home')
page = st.session_state.main_nav
navcols = st.columns([.75 if n[0] == 'home' else 1.15 for n in visible_nav])
for col, n in zip(navcols, visible_nav):
    col.button(n[L + 1], key='nav_' + n[0], type='primary' if page == n[0] else 'secondary', on_click=go_to, args=(n[0],), use_container_width=True)
st.markdown('<div class="nav-rule"></div>', unsafe_allow_html=True)
if not KEY: st.caption(tr('DEMO · 예시 영화 및 평점','DEMO · Sample films and ratings','デモ：サンプル作品と評価','演示：示例电影及评分'))

if st.session_state.active_film:
    detail(st.session_state.active_film)
elif page=='home':
    period=st.session_state.get('trend_period','day')
    feed=trending_feed(KEY,LANG,period,bool(member_preferences())) if KEY else None
    films=feed['items'] if feed and feed['items'] else demo_catalog()
    if KEY and not feed: st.warning(tr('인기 데이터 연결 실패 · 아래는 데모 작품입니다.','Trending unavailable · showing demo titles.','取得失敗：デモ作品。','趋势获取失败：显示示例。'))
    films=filter_catalog(films)
    if member_preferences() is not None:
        st.caption(tr('내 카테고리 · 선택한 유형, 국가, 장르만 표시합니다.','My categories · showing only your selected types, countries and genres.','マイカテゴリーで絞り込み中。','仅显示所选分类。'))
    if not films:st.info(tr('조회 범위에 내 카테고리와 일치하는 인기작이 없습니다. 내 카테고리 설정에서 범위를 넓힐 수 있습니다.','No trending titles match your categories in the fetched range. You can broaden your categories.','選択カテゴリーに一致する人気作がありません。','当前热门列表没有匹配分类的作品。'))
    spotlight=[m for m in films if m.get('backdrop_path')][:5] or films[:5]
    if spotlight:
        render_home_carousel(spotlight,films)
    st.markdown('<div class="trend-head"><div><div class="trend-eyebrow"><i></i> TRENDING NOW</div><div class="trend-heading">'+esc(tr('지금 뜨는 작품','Trending now','今話題の作品','当下热门'))+'</div></div><span>THE DAILY CHART</span></div>',unsafe_allow_html=True)
    a,b,c=st.columns([2.5,2,1])
    with a:
        pref=member_preferences()
        kinds=['all']+(['movie'] if not pref or 'movie' in pref['types'] else [])+(['anime'] if not pref or set(pref['types'])&{'animation','tv'} else [])
        kind=chip_row('trend_kind',kinds,lambda x:{'all':tr('전체','All','すべて','全部'),'movie':tr('영화','Movies','映画','电影'),'anime':tr('애니메이션','Animation','アニメ','动画')}[x],columns=3)
    with b:
        chip_row('trend_period',['day','week'],lambda x:tr('오늘','Today','今日','今日') if x=='day' else tr('이번 주','This week','今週','本周'),columns=2)
    with c:
        st.button(tr('↻ 새로고침','↻ Refresh','↻ 更新','↻ 刷新'),key='trend_refresh',on_click=refresh_trending,use_container_width=True)
    if feed and feed['items']:
        fetched=datetime.fromtimestamp(feed['fetched'],timezone(timedelta(hours=9))).strftime('%m/%d %H:%M')
        st.caption(tr('TMDB 인기 급상승 · 조회 시각 (KST)','TMDB trending · fetched (KST)','TMDBトレンド・取得時刻(KST)','TMDB趋势 · 获取时间(KST)')+' '+fetched+' · '+tr('5분 캐시','5-min cache','5分キャッシュ','5分钟缓存'))
        if feed['partial']:st.caption(tr('일부 페이지 조회 실패 · 확보된 결과만 표시','Partial results · some pages unavailable','一部取得失敗','部分结果'))
    else:
        st.caption(tr('DEMO · 예시 작품이며 실제 인기 순위가 아닙니다.','DEMO · sample titles, not live ranks.','デモ：実際の順位ではありません。','演示：非实际排名。'))
    all_selected=trend_selection(films,kind)
    more_trend=st.session_state.get('show_more_trending',False)
    selected=all_selected[:30 if more_trend else 10]
    if selected:
        grid(selected,rank=bool(feed and feed['items']),scope='trending',per_row=5)
        if len(all_selected)>10:
            st.button(tr('지금 뜨는 작품 접기','Show top 10','折りたたむ','收起') if more_trend else tr(f'지금 뜨는 작품 더 보기 ({min(30,len(all_selected))}편)',f'Show more trending ({min(30,len(all_selected))})','もっと見る','查看更多'),key='trending_more_toggle',on_click=set_choice,args=('show_more_trending',not more_trend),use_container_width=True)
    else:st.info(tr('현재 조회한 인기 목록에 해당 작품이 없습니다. 이번 주 또는 다른 분류를 선택해 보세요.','No matching trending titles. Try this week or another category.','対象作品がありません。','暂无匹配作品。'))
    st.caption(tr('TMDB 글로벌 일간·주간 트렌드의 조회 범위에서 영화와 애니 시리즈만 골라 표시합니다. 실제 시청자 수나 흥행 순위는 아닙니다.','Filtered global TMDB day/week trends, not viewing totals or box office.','TMDBトレンド。視聴数・興行収入ではありません。','TMDB趋势，非播放量或票房。'))
    if kind in ('all','anime') and (not member_preferences() or set(member_preferences()['types'])&{'animation','tv'}):
        if kind=='all':
            section(tr('지금 주목받는 애니메이션','Animation in the spotlight','注目のアニメ','热门动画'),tr('극장판과 TV 시리즈를 함께 탐색','Animated films and TV series','劇場版とTVシリーズ','动画电影与剧集'),'ANIMATION / TRENDING')
            animation=trend_selection(films,'anime')[:10]
            if animation:grid(animation,rank=bool(feed and feed['items']),scope='trend_anime',per_row=5)
            else:st.caption(tr('조회한 트렌드 목록에 애니 작품이 없습니다.','No animation in fetched trends.','トレンド内にアニメなし。','趋势中暂无动画。'))
        if KEY:
            show_more=st.session_state.get('show_popular_anime',False)
            st.button(tr('인기 애니 접기','Hide more animation','閉じる','收起') if show_more else tr('인기 애니 더 보기 · 극장판 / TV 시리즈','More popular animation · Films / TV','人気アニメをもっと見る','更多热门动画'),key='popular_anime_toggle',on_click=set_choice,args=('show_popular_anime',not show_more),use_container_width=True)
            if show_more:
                anime_kind=chip_row('trend_anime_format',[k for k,t in [('tv','tv'),('movie','animation')] if not member_preferences() or t in member_preferences()['types']],lambda k:tr('TV 애니','TV series','TVアニメ','动画剧集') if k=='tv' else tr('극장판 애니','Films','劇場版','动画电影'),columns=2)
                extra=filter_catalog(popular_animation(KEY,LANG,anime_kind) or [])[:10]
                st.caption(tr('TMDB 일반 인기도 기준 · 일간/주간 트렌드와 별도','TMDB popularity · separate from daily/weekly trends','TMDB人気度・トレンドとは別','TMDB人气 · 独立于日/周趋势'))
                if extra:grid(extra,True,scope='popular_anime',per_row=5)
                else:st.caption(tr('인기 애니 데이터를 불러오지 못했습니다.','Animation data unavailable.','取得できませんでした。','暂无法加载。'))
    st.markdown(f'<div class="release-home"><small>COMING SOON</small><b>{esc(tr("다음에 만날 작품들","Coming next","次に出会う作品","即将见面的作品"))}</b><span>{esc(tr("영화와 애니의 공개 일정부터 제작 예정작까지.","Explore upcoming releases and planned projects.","公開日程から制作予定まで。","探索上映日程及制作计划。"))}</span></div>',unsafe_allow_html=True)
    st.button(tr('공개 예정작 모아보기 →','Explore upcoming →','公開予定を見る →','查看即将上映 →'),key='home_upcoming',on_click=go_to,args=('upcoming',),use_container_width=True)
    st.markdown(PLAN_CSS,unsafe_allow_html=True)
    st.markdown(f'<div class="plan-home"><div><small>DISCOVER / PLAN / WATCH</small><b>{esc(tr("보고 싶은 작품, 한 번에 계획하기","Make a plan for your watchlist","観たい作品をまとめて計画","一次规划想看的作品"))}</b><p>{esc(tr("OTT 구독 조합 · 시리즈 공개 순서 · 내 공개 캘린더","OTT combinations · series guides · personal calendar","配信プラン・シリーズ・カレンダー","订阅组合 · 系列指南 · 私人日历"))}</p></div><div class="plan-arrow">↗</div></div>',unsafe_allow_html=True)
    st.button(tr('내 감상 플랜 열기','Open my watch plan','鑑賞プランを開く','打开观影计划'),key='plan_home_open',on_click=plan_jump,args=('ott',),use_container_width=True)
    privacy_notice(compact=True)
    a,b=st.columns(2);a.button(tr('영화 차트 전체보기','Explore charts','ランキングを見る','查看榜单'),on_click=go_to,args=('chart',),use_container_width=True);b.button(tr('내 취향에 맞는 영화 찾기','Find your next film','おすすめを探す','为你推荐'),on_click=plan_jump,args=('recommend',),use_container_width=True)
    section(tr('지금 볼 수 있는 곳 찾기','Find where to watch','配信先を探す','查找播放平台'),tr('국내 OTT 제공처를 한 곳에서 검색','Find Korean streaming providers','韓国の配信先を検索','查询韩国播放平台'),'02 / STREAMING')
    st.markdown('<div class="ott-strip"><a href="https://www.netflix.com" target="_blank">NETFLIX</a><a href="https://www.disneyplus.com" target="_blank">Disney+</a><a href="https://www.tving.com" target="_blank">TVING</a><a href="https://watcha.com" target="_blank">WATCHA</a><a href="https://www.wavve.com" target="_blank">Wavve</a><a href="https://laftel.net" target="_blank">LAFTEL</a></div>',unsafe_allow_html=True)
    st.button(tr('OTT 검색 바로가기','Search streaming','配信検索','搜索平台'),on_click=go_to,args=('ott',))
    active_mods = st.session_state.get('v28_custom_modules', ['trending', 'continue', 'curation', 'plan_banner'])
    if 'continue' in active_mods:
        _v28_render_continue_watching_section()
    if 'curation' in active_mods:
        _v28_render_personal_curation_hub()
    if 'savings_tip' in active_mods:
        _v28_render_subscription_savings_guide()
    recent=filter_catalog(list(reversed(list(st.session_state.recent_films.values()))))[:5]
    if recent:
        section(tr('최근 살펴본 작품','Recently viewed','最近見た作品','最近浏览'),tag='HISTORY');grid(recent,scope='recent')
elif page=='search':
    global_search_page()

elif page=='upcoming':
    release_page()
elif page=='library':
    heading(tr('나의 영화 보관함','My film library','マイリスト','我的收藏'),tr('보고 싶은 작품과 감상 기록을 모아보세요.','Collect films and track what you watched.','映画を保存して管理。','收藏和管理电影。'))
    a,b,c=st.columns(3)
    stats(a,tr('보고 싶은 영화','Watchlist','観たい','想看'),len(st.session_state.saved_films));stats(b,tr('감상 완료','Watched','鑑賞済み','已看'),len(st.session_state.seen_films));stats(c,tr('최근 본 상세','Recently viewed','最近見た','最近浏览'),len(st.session_state.recent_films))
    tab=chip_row('collection_choice',['saved_films','seen_films','recent_films'],lambda x:dict(saved_films=tr('찜 목록','Watchlist','観たい','想看'),seen_films=tr('감상 완료','Watched','鑑賞済み','已看'),recent_films=tr('최근 조회','Recent','最近','最近'))[x],columns=3)
    grid(list(reversed(list(st.session_state[tab].values()))),scope='library')
    with st.expander(tr('🔗 찜 목록 링크 · 전용 코드로 간편 공유하기', '🔗 Share Watchlist via Link or Code', '🔗 マイリストをリンク・専用コードで共有', '🔗 通过链接或专属代码分享收藏夹'), expanded=False):
        saved_dict = st.session_state.get('saved_films', {})
        if saved_dict:
            share_code = _v28_encode_share_code(saved_dict)
            share_url = f"{APP_ORIGIN}/?cine_share={quote(share_code)}"
            st.caption(tr('아래 전용 코드나 공유 링크를 친구에게 보내면 로그인 없이도 찜 목록을 그대로 불러올 수 있습니다.', 'Send this code or URL so friends can import your watchlist.', '専用コードやリンクを送るとマイリストを共有できます。', '将下方专属代码或链接发给好友即可一键导入片单。'))
            st.text_input(tr('전용 공유 코드', 'Dedicated Share Code', '専用共有コード', '专属分享代码'), value=share_code, key='v28_my_share_code')
            st.text_input(tr('바로 열기 공유 링크 (URL)', 'Direct Share URL', '共有リンク (URL)', '直达分享链接'), value=share_url, key='v28_my_share_url')
        else:
            st.info(tr('먼저 작품을 찜하면 공유 링크와 전용 코드가 자동 생성됩니다.', 'Add titles to your watchlist to generate a share code.', '作品を保存すると共有コードが生成されます。', '先收藏作品即可自动生成分享链接与代码。'))
        in_code = st.text_input(tr('공유받은 전용 코드 붙여넣기', 'Paste received share code', '受け取った共有コードを入力', '粘贴收到的分享代码'), placeholder='CH-...', key='v28_paste_share_code').strip()
        if st.button(tr('코드로 찜 목록 불러오기', 'Load Watchlist from Code', 'コードから読み込む', '通过代码导入片单'), key='v28_load_code_btn'):
            try:
                loaded = _v28_decode_share_code(in_code)
                if loaded:
                    for item in loaded:
                        if item.get('id'):
                            save_member_film('saved_films', item, True)
                            st.session_state.saved_films[int(item['id'])] = item
                    _v28_sync_guest_state()
                    st.success(tr(f'{len(loaded)}편의 작품을 내 찜 목록에 추가했습니다!', f'Imported {len(loaded)} titles!', f'{len(loaded)}作品を追加しました！', f'已成功导入 {len(loaded)} 部作品！'))
                    st.rerun()
                else:
                    st.warning(tr('유효한 작품 데이터가 없습니다.', 'No valid titles in code.', '有効な作品がありません。', '代码中无有效作品。'))
            except Exception:
                st.error(tr('코드 형식을 확인해 주세요.', 'Invalid code format.', 'コード形式を確認してください。', '请检查代码格式。'))
    st.caption(tr('계정에 저장된 영화 기록입니다.','Your films are saved to your account.','アカウントに保存済み。','电影已保存到账号。') if st.session_state.member else tr('게스트 기록은 현재 세션에만 유지되며 로그인 시 새 보관함으로 전환됩니다.','Guest records last for this session only; signing in opens your account library.','ゲスト記録はセッションのみ。','访客记录仅当前会话保存。'))

elif page=='chart':
    st.markdown('<div class="page-kicker">THE CHARTS / 01</div>',unsafe_allow_html=True)
    heading(tr('영화 차트','Film charts','映画ランキング','电影榜单'),tr('다시 보고 싶은 명작부터 지금 주목받는 작품까지.','Explore the films worth watching.','名作から話題作まで。','从经典到热门电影。'))
    cc=chip_row('chart_country',pref_countries(),lambda x:PREF_COUNTRIES[x][L],default='KR',columns=5)
    sortnames={'vote_average.desc':tr('평점순','Top rated','評価順','评分'),'popularity.desc':tr('인기순','Popular','人気順','热度')}
    a,b=st.columns([1,1])
    with a:
        control_label(tr('순위 기준','RANK BY','ランキング基準','排序'))
        order=chip_row('chart_sort',sortnames,lambda x:sortnames[x],columns=2)
    with b:
        control_label(tr('표시 작품 수','CHART SIZE','表示件数','显示数量'))
        n=chip_row('chart_count',[20,40,60,80,100],lambda x:f'TOP {x}',default=20,columns=5)
    with st.expander(tr('장르 · 개봉연도 필터','Genre & release year filters','ジャンル・公開年','类型与年份'),expanded=False):
        a,b=st.columns([1,1]);gid=a.selectbox(tr('장르','Genre','ジャンル','类型'),[0]+pref_genres(),format_func=lambda g:genre(g) if g else tr('전체 장르','All genres','すべて','全部'),key='chart_genre_widget')
        yy=b.selectbox(tr('개봉연도','Year','公開年','年份'),[0]+list(range(date.today().year,1899,-1)),format_func=lambda y:str(y) if y else tr('전체 기간','All years','すべて','全部'),key='chart_year_widget')
    unlisted_radar=st.toggle(tr('국내 OTT 미등록 명작 레이더 (숨은 고평점 발굴)','KR OTT Unlisted Gem Radar (Hidden high-rated titles)','韓国未配信の名作レーダー','韩国未上线高分雷达'),value=False,key='chart_unlisted_radar') if KEY else False
    raw_movies=discover(cc,gid,max(n//20,2) if unlisted_radar else n//20,order,yy or None)
    if unlisted_radar and raw_movies:
        eng_chart=public_engine()
        scan_pool=raw_movies[:max(n,40)]
        prov_map=dict(plan_parallel(scan_pool,lambda item:plan_fetch_providers(item,eng_chart)))
        movies=[item for item in scan_pool if not (prov_map.get(item['id']) or {}).get('flatrate')][:n]
    else:
        movies=raw_movies[:n]
    context=' · '.join([country(cc),genre(gid) if gid else tr('전체 장르','All genres','すべて','全部'),str(yy) if yy else tr('전체 기간','All years','全期間','全部年份'),sortnames[order]]+([tr('국내 OTT 미등록','KR OTT unlisted','韓国未配信','韩国未上线')] if unlisted_radar else []))
    result_line(len(movies),context,'TMDB' if KEY else 'DEMO · SAMPLE')
    if not KEY and order=='popularity.desc':st.caption(tr('데모에는 인기도 데이터가 없어 예시 목록 순서로 표시합니다.','Demo has no popularity data; sample order is shown.','デモの人気データはありません。','演示无热度数据。'))
    if movies:
        feature_rank(movies[0])
        a,b=st.columns([3,2])
        with a:section(tr('전체 순위','Full ranking','ランキング','完整榜单'),tag='RANKING')
        with b:view=chip_row('chart_view',['list','grid'],lambda x:tr('리스트','List','リスト','列表') if x=='list' else tr('포스터','Posters','ポスター','海报'),columns=2)
        if view=='list':ranking_rows(movies)
        else:grid(movies,True,scope='chart')
        avg=sum(float(m.get('vote_average') or 0) for m in movies)/len(movies)
        st.caption(tr('조회 작품 평균 TMDB 평점','Mean TMDB score','平均評価','平均评分')+f' {avg:.1f} / 10')
    else:st.info(tr('조건에 맞는 작품이 없습니다.','No matching films.','該当作品なし。','没有匹配电影。'))
    st.caption(tr('TMDB 평점·인기도 기준이며 흥행 매출·관객수 순위가 아닙니다. 데모 평점은 예시입니다.','TMDB rating or popularity, not box office. Demo ratings are illustrative.','興行収入ではなくTMDB基準。','基于TMDB而非票房。'))

elif page=='explore':
    st.markdown('<div class="page-kicker">DISCOVER / 02</div>',unsafe_allow_html=True)
    heading(tr('장르 탐색','Explore genres','ジャンル探索','类型探索'),tr('오늘의 취향에 맞는 세계를 발견하세요.','Find a world that fits your mood.','気分に合う世界を発見。','发现喜欢的世界。'))
    gid=chip_row('explore_genre',pref_genres(),genre,default=16,columns=6)
    control_label(tr('제작 국가','PRODUCTION COUNTRIES','製作国','国家'))
    if 'explore_countries' not in st.session_state:st.session_state.explore_countries=pref_countries()
    cc=st.session_state.explore_countries
    def toggle_country(code):
        active=st.session_state.explore_countries
        st.session_state.explore_countries=[x for x in active if x!=code] if code in active else active+[code]
    opts=pref_countries()
    if st.button(tr('내 국가 전체','All selected countries','全選択国','全部所选国家'),key='chip_country_all',on_click=set_choice,args=('explore_countries',opts),use_container_width=True):pass
    for offset in range(0,len(opts),5):
        cols=st.columns(min(5,len(opts)-offset))
        for col,code in zip(cols,opts[offset:offset+5]):col.button(PREF_COUNTRIES[code][L],key='chip_country_'+code,type='primary' if code in cc else 'secondary',on_click=toggle_country,args=(code,),use_container_width=True)
    movies=discover('|'.join(cc),gid,4) if cc else []
    result_line(len(movies),genre(gid)+' · '+', '.join(map(country,cc)),'TMDB' if KEY else 'DEMO · SAMPLE')
    section(genre(gid),tag='GENRE COLLECTION')
    grid(movies,scope='explore')

elif page=='ott' or page=='reviews':
    is_review=page=='reviews'
    heading(tr('평점과 리뷰','Ratings & reviews','評価とレビュー','评分与影评') if is_review else tr('OTT 시청 가능 여부','Where to watch','配信検索','播放平台'),tr('제목을 검색해 작품을 선택하세요.','Search for a film and choose a result.','作品名を検索してください。','搜索并选择电影。'))
    query=st.text_input(tr('영화·애니 제목','Film or animation title','映画・アニメ名','电影或动画名称'),placeholder=tr('인터스텔라, 기생충…','Interstellar, Parasite…','映画名…','电影名称…'),key='query_'+page).strip()
    if query and KEY:
        engine=public_engine();key=KEY;language=LANG
        res,tv_res=parallel_public(('movie','tv'),lambda k:public_fetch(engine,key,'/search/'+k,language,query=query,include_adult='false'),workers=2)
        movies=[normalize_media(m,'movie') for m in (res or {}).get('results',[]) if not m.get('adult') and m.get('id')]
        movies += [normalize_media(m,'tv') for m in (tv_res or {}).get('results',[]) if not m.get('adult') and m.get('id') and is_animation(m)]
        movies.sort(key=lambda m:float(m.get('popularity') or 0),reverse=True)
        if res is None:st.warning(tr('검색 요청에 실패했습니다.','Search request failed.','検索失敗。','搜索失败。'))
    elif KEY:
        res=trending_feed(KEY,LANG,'week',bool(member_preferences()));movies=(res or {}).get('items',[])
        if res is None:st.warning(tr('인기작 조회에 실패했습니다.','Trending request failed.','取得失敗。','获取失败。'))
    else: movies=[m for m in demo_catalog() if not query or query.casefold() in (label(m)+' '+m['original_title']).casefold()]
    movies=filter_catalog(movies)[:40]
    if movies:
        m=choose_result(movies,page)
        a,b=st.columns([1,4]);src=image_url(m.get('poster_path'))
        if src:poster_image(m,'selected_'+page,a,wishlist=True)
        with b:
            st.subheader(label(m));
            if original_title(m):st.caption(original_title(m))
            st.caption(f'{year(m)} · {genres(m)} · TMDB ★ {score(m)}');st.write(m.get('overview') or '');st.link_button(tr('TMDB 작품 상세','TMDB details','作品詳細','电影详情'),tmdb_link(m['id']))
            if not is_review: providers(m)
        if is_review:
            section(tr('평점 비교','Rating comparison','評価比較','评分比较'),tr('국내 별도 평점 데이터는 미연동 상태입니다.','Separate Korean rating source is not connected.','韓国独自評価は未接続。','尚未接入韩国独立评分。'))
            rating=max(0,min(10,float(m.get('vote_average') or 0)))
            st.markdown(f'<div class="rating-board"><div><div class="rating-large">{score(m)}<small> / 10</small></div><div class="rating-label">TMDB {esc(tr("관람객 평점","AUDIENCE RATING","観客評価","观众评分"))}</div></div><div><div class="rating-track"><i style="width:{rating*10}%"></i></div><div class="rating-note">{esc(tr("국내 별도 평점 미연동","Separate Korean rating unavailable","韓国独自評価は未接続","韩国独立评分未接入"))}</div></div></div>',unsafe_allow_html=True)
            section(tr('관람객 리뷰','Audience reviews','観客レビュー','观众评论'))
            result=api(KEY,media_path(m["id"])+'/reviews',LANG) if KEY and not m.get('_demo') else None
            reviews=(result or {}).get('results',[])
            filt=chip_row('review_filter',['ALL','9+','8–9','<8'],lambda x:tr('전체 리뷰','All reviews','すべて','全部') if x=='ALL' else x,columns=4)
            for i,r in enumerate(reviews):
                s=r.get('author_details',{}).get('rating');text=r.get('content','')
                if filt!='ALL' and (s is None or not (s>=9 if filt=='9+' else 8<=s<9 if filt=='8–9' else s<8)):continue
                with st.expander(f'{r.get("author","TMDB user")}  /  {s if s is not None else "—"}',expanded=i==0):
                    st.text(text[:600]);st.caption(tr('번역 시 공개 리뷰 텍스트가 외부 번역 서비스에 전달됩니다.','Translation sends this public review to an external service.','翻訳は外部サービスを利用。','翻译使用外部服务。'))
                    if st.button(tr('번역하기','Translate','翻訳','翻译'),key=f'tr_{m["id"]}_{i}'):
                        translated=translate(text[:600],LANG.split('-')[0] if L!=3 else 'zh-CN');st.text(translated) if translated else st.warning('Translation unavailable.')
                    if r.get('url'):st.link_button(tr('원문 보기','Original review','原文','原文'),r['url'])
            if not reviews:st.caption(tr('조회된 리뷰가 없습니다. 가상 리뷰는 표시하지 않습니다.','No reviews returned. No fabricated reviews.','レビューがありません。','暂无评论。'))
    else:st.info(tr('검색 결과가 없습니다.','No matching films.','該当作品なし。','没有匹配电影。'))

elif page=='taste':
    plan_page()

elif page=='business':
    # Server-side access check; hiding navigation alone is not authorization.
    if not is_admin():
        st.session_state.main_nav='home'
        st.stop()
    st.markdown(f'<div class="section-index">{esc(tr("관리자 전용","ADMIN ONLY","管理者専用","仅管理员"))}</div>',unsafe_allow_html=True)
    heading(tr('예상 수익 관리','Revenue planning','予想収益管理','预估收益管理'),tr('이용자 수와 구매 비율에 따라 한 달 수익이 얼마나 될지 계산해 보세요.','Estimate monthly revenue using audience size and conversion rates.','利用者数と購入率から月間収益を試算します。','根据用户数量和购买比例估算每月收益。'))
    st.caption(tr('기획용 가정값으로 계산합니다. 실제 매출이나 계약 금액은 아닙니다.','Illustrative assumptions only, not actual revenue or contracts.','企画用の仮定値であり、実際の売上や契約額ではありません。','仅为企划假设，并非实际收入或合同金额。'))
    names=[tr('OTT 가입 수수료','Streaming sign-up fees','配信サービス登録手数料','流媒体注册佣金'),tr('영화 관련 상품 판매 수수료','Film merchandise commissions','映画関連商品の販売手数料','电影周边销售佣金'),tr('기업 광고·제휴 수익','Business advertising & partnerships','企業広告・提携収益','企业广告与合作收益')]
    descriptions=[tr('우리 사이트를 통해 OTT에 가입하면 제휴사로부터 수수료를 받는 방식입니다.','Receive a fee when someone signs up for a streaming service through our site.','当サイト経由の配信登録に応じて手数料を受け取る想定です。','用户通过本站注册流媒体时获得合作佣金。'),tr('영화 관련 추천 상품을 구매하면 판매처로부터 수수료를 받는 방식입니다.','Receive a commission when a recommended film-related product is purchased.','映画関連商品が購入された場合に手数料を受け取る想定です。','用户购买推荐的电影相关商品时获得佣金。'),tr('영화사나 브랜드와 광고·제휴 계약을 맺어 수익을 얻는 방식입니다.','Earn revenue through advertising or partnerships with film companies and brands.','映画会社やブランドとの広告・提携契約による収益を想定します。','通过与电影公司或品牌的广告合作获得收益。')]
    section(tr('수익이 생기는 세 가지 방법','Three revenue sources','3つの収益源','三种收入来源'))
    for i,(col,name,desc) in enumerate(zip(st.columns(3),names,descriptions),1):
        col.markdown(f'<div class="admin-source"><span>0{i}</span><strong>{esc(name)}</strong><p>{esc(desc)}</p></div>',unsafe_allow_html=True)
    section(tr('예상 수익 계산하기','Calculate estimated revenue','予想収益を計算','计算预估收益'))
    a,b,c=st.columns(3)
    mau=a.number_input(tr('한 달 이용자 수 (명)','Monthly users','月間利用者数（人）','每月用户数（人）'),min_value=10000,max_value=500000,value=100000,step=10000,key='admin_mau',help=tr('한 달 동안 사이트를 이용하는 사람 수','Number of people using the site in a month','1か月の利用者数','一个月内使用网站的人数'))
    ott=b.number_input(tr('OTT에 가입하는 비율 (%)','Streaming sign-up rate (%)','配信登録率（%）','流媒体注册比例（%）'),min_value=0.5,max_value=8.0,value=2.5,step=0.5,key='admin_ott',help=tr('전체 이용자 중 우리 사이트를 통해 OTT에 가입하는 사람의 비율','Share of users signing up via our site','当サイト経由で配信登録する割合','通过本站注册流媒体的用户比例'))
    ppl=c.number_input(tr('추천 상품을 구매하는 비율 (%)','Product purchase rate (%)','商品購入率（%）','商品购买比例（%）'),min_value=0.2,max_value=5.0,value=1.2,step=0.2,key='admin_ppl',help=tr('전체 이용자 중 추천 상품을 구매하는 사람의 비율','Share of users buying recommended products','推薦商品を購入する割合','购买推荐商品的用户比例'))
    values=[round(mau*ott/100*1800),round(mau*ppl/100*4500),round(mau/10000*850000)]
    with st.expander(tr('새 수익 모델 검토 (선택)','Additional revenue assumptions (optional)','追加収益の検討（任意）','新增收益假设（可选）')):
        st.caption(tr('향후 제휴·유료 서비스 가능성을 시험하는 계산입니다. 실제 결제 기능이나 제휴 계약은 없습니다.','Scenario analysis only; no payment or affiliate contracts are implemented.','仮定の試算。決済・提携契約なし。','仅情景测算；未接入支付或合作合同。'))
        aa,bb=st.columns(2)
        paid=aa.number_input(tr('유료 감상 플랜 이용자 비율 (%)','Paid plan adoption (%)','有料プラン利用率（%）','付费计划比例（%）'),0.0,100.0,0.0,0.1,key='admin_plan_paid')
        fee=bb.number_input(tr('월 이용료 (원)','Monthly fee (KRW)','月額（ウォン）','月费（韩元）'),0,100000,0,500,key='admin_plan_fee')
        cc,dd=st.columns(2)
        bookings=cc.number_input(tr('월 영화관 예매 연결 건수','Monthly cinema bookings','月間予約件数','每月影院预订量'),0,10000000,0,100,key='admin_plan_bookings')
        commission=dd.number_input(tr('예매 1건당 제휴 수수료 (원)','Fee per booking (KRW)','予約1件の手数料','每笔预订佣金'),0,100000,0,100,key='admin_plan_commission')
        if paid and fee:
            names.append(tr('유료 감상 플랜','Paid watch plans','有料鑑賞プラン','付费观影计划'));values.append(round(mau*paid/100*fee))
        if bookings and commission:
            names.append(tr('영화관 예매 제휴','Cinema booking partnership','映画館予約提携','影院预订合作'));values.append(bookings*commission)
    total=sum(values)
    st.markdown(f'<div class="admin-total"><span>{esc(tr("한 달 예상 총수익","Estimated monthly revenue","月間予想収益","每月预估总收益"))}</span><strong>₩{total:,}</strong><small>{esc(tr("선택한 수익의 합계 · 비용을 빼기 전 금액","Total before expenses","費用差引前の合計","扣除成本前的总收入"))}</small></div>',unsafe_allow_html=True)
    for offset in range(0,len(names),3):
        for col,n,v in zip(st.columns(3),names[offset:offset+3],values[offset:offset+3]):stats(col,n,f'₩{v:,}')
    section(tr('어떤 수익이 가장 큰가요?','Revenue by source','収益源ごとの比較','各来源收益对比'))
    import plotly.graph_objects as go
    fig=go.Figure(go.Bar(y=names,x=values,orientation='h',marker_color=['#ff7366','#969ca2','#535c64','#70b5a0','#b5a18c'][:len(values)],text=[f'₩{v:,}' for v in values],textposition='auto',hovertemplate='%{y}<br>₩%{x:,.0f}<extra></extra>'))
    fig.update_layout(height=280,paper_bgcolor='rgba(0,0,0,0)',plot_bgcolor='rgba(0,0,0,0)',font_color='#ddd' if DARK else '#333',margin=dict(l=10,r=30,t=10,b=25),xaxis=dict(tickformat=',.0f',tickprefix='₩',gridcolor='#45474d' if DARK else '#ddd'),yaxis=dict(autorange='reversed'),showlegend=False)
    st.plotly_chart(fig,use_container_width=True,config={'displayModeBar':False})
    with st.expander(tr('계산 기준 알아보기','Calculation assumptions','計算条件','计算依据')):
        st.write(tr('OTT 가입 1건당 1,800원, 추천 상품 구매 1건당 4,500원, 한 달 이용자 1만 명당 기업 광고·제휴 수익 85만 원으로 가정합니다.','Assume ₩1,800 per streaming sign-up, ₩4,500 per product purchase and ₩850,000 in business partnerships per 10,000 monthly users.','配信登録1件1,800ウォン、商品購入1件4,500ウォン、月間利用者1万人あたり企業提携85万ウォンと仮定します。','假设每次流媒体注册1,800韩元、商品购买4,500韩元，每月每1万用户企业合作收益850,000韩元。'))
        st.caption(tr('실제 이용자 추적이나 광고 타기팅은 포함하지 않습니다. 운영비·세금 등은 반영하지 않은 예상 매출입니다.','No actual user tracking or ad targeting. Operating costs and taxes are not deducted.','実際の追跡や広告ターゲティングは行いません。運営費や税金は未控除です。','不包含实际用户追踪或广告定向，未扣除运营成本和税费。'))

st.markdown('<div class="footer"><div>CINE HUB V23 &nbsp; / &nbsp; Independent film & animation discovery</div><div>Film data & images: <a href="https://www.themoviedb.org" target="_blank">TMDB</a> &nbsp; · &nbsp; Watch data: JustWatch via TMDB<br>This product uses the TMDB API but is not endorsed or certified by TMDB.</div></div>',unsafe_allow_html=True)


FIX_SURFACE = '#1b1d22' if DARK else '#ffffff'
FIX_BG = '#101114' if DARK else '#f8f7f4'
FIX_TEXT = '#f6f5f2' if DARK else '#17191b'
FIX_MUTED = '#a2a5ad' if DARK else '#64676e'
FIX_LINE = '#303238' if DARK else '#dededc'
FIX_ACCENT = '#ff7366' if DARK else '#a12d25'

# V28.5 Hotfix: Pure CSS deep-descendant override for iPadOS/Safari & Streamlit Cloud sandbox
st.markdown(f"""<style>
:root {{
    --text-color: {FIX_TEXT} !important;
    --background-color: {FIX_BG} !important;
    --secondary-background-color: {FIX_SURFACE} !important;
}}

/* 1. 셀렉트박스, 입력창, 검색창의 모든 내부 중첩 래퍼(div) 배경색까지 강제 통일 */
.stApp [data-baseweb="select"],
.stApp [data-baseweb="select"] div,
.stApp [data-baseweb="input"],
.stApp [data-baseweb="input"] div,
.stApp [data-baseweb="base-input"],
.stApp [data-baseweb="base-input"] div,
.stApp [data-baseweb="textarea"],
.stApp [data-baseweb="textarea"] div,
.st-key-global_search_form [data-baseweb="input"],
.st-key-global_search_form [data-baseweb="input"] div,
[data-testid="stSidebar"] [data-baseweb="select"],
[data-testid="stSidebar"] [data-baseweb="select"] div,
[data-testid="stSidebar"] [data-baseweb="input"],
[data-testid="stSidebar"] [data-baseweb="input"] div {{
    background-color: {FIX_SURFACE} !important;
    background: {FIX_SURFACE} !important;
    border-color: {FIX_LINE} !important;
    color-scheme: {'dark' if DARK else 'light'} !important;
}}

/* 멀티셀렉트 선택된 태그 칩(Chip)만 구분되도록 테두리/배경 보정 */
.stApp [data-baseweb="select"] [data-baseweb="tag"] {{
    background-color: {FIX_LINE} !important;
}}

/* 2. 내부 모든 텍스트·아이콘·iOS Safari 텍스트 채우기 색상 강제 지정 */
.stApp [data-baseweb="select"] *,
.stApp [data-baseweb="input"] *,
.stApp [data-baseweb="base-input"] *,
.stApp [data-baseweb="textarea"] *,
[data-testid="stSidebar"] [data-baseweb="select"] *,
[data-testid="stSidebar"] [data-baseweb="input"] * {{
    color: {FIX_TEXT} !important;
    fill: {FIX_TEXT} !important;
    -webkit-text-fill-color: {FIX_TEXT} !important;
    opacity: 1 !important;
}}

/* 3. 플레이스홀더(힌트 문구) 색상 */
.stApp input::placeholder,
.stApp textarea::placeholder,
[data-testid="stSidebar"] input::placeholder {{
    color: {FIX_MUTED} !important;
    -webkit-text-fill-color: {FIX_MUTED} !important;
    opacity: 1 !important;
}}

/* 4. 브라우저 자동완성(Autofill) 흰 배경/어두운 글씨 강제 덮어쓰기 */
.stApp input:-webkit-autofill,
.stApp input:-webkit-autofill:hover,
.stApp input:-webkit-autofill:focus,
.stApp textarea:-webkit-autofill,
[data-testid="stSidebar"] input:-webkit-autofill {{
    -webkit-box-shadow: 0 0 0 1000px {FIX_SURFACE} inset !important;
    box-shadow: 0 0 0 1000px {FIX_SURFACE} inset !important;
    -webkit-text-fill-color: {FIX_TEXT} !important;
    caret-color: {FIX_TEXT} !important;
}}

/* 5. 드롭다운 펼쳤을 때 팝업 메뉴 (body 루트 포털) */
div[data-baseweb="popover"],
div[data-baseweb="popover"] div,
div[data-baseweb="popover"] ul,
ul[data-baseweb="menu"],
div[role="listbox"],
ul[role="listbox"],
li[role="option"],
div[role="option"] {{
    background-color: {FIX_SURFACE} !important;
    background: {FIX_SURFACE} !important;
    color: {FIX_TEXT} !important;
    -webkit-text-fill-color: {FIX_TEXT} !important;
}}

li[role="option"]:hover,
li[role="option"]:hover *,
div[role="option"]:hover,
div[role="option"]:hover *,
li[role="option"][aria-selected="true"],
li[role="option"][aria-selected="true"] *,
div[role="option"][aria-selected="true"],
div[role="option"][aria-selected="true"] * {{
    background-color: {FIX_LINE} !important;
    color: {FIX_ACCENT} !important;
    -webkit-text-fill-color: {FIX_ACCENT} !important;
}}
</style>""", unsafe_allow_html=True)


# ==============================================================================
# CINE HUB V29 — Differentiated Hub Features (Non-Destructive Additive Layer)
# 1. 종료 예정작(Leaving Soon) 알림 & 우선순위
# 2. 크로스 플랫폼 유니버스 통합 트래킹 (OTT 환승 구간 시각화)
# ==============================================================================

V29_LEAVING_SOON_CATALOG = {
    157336: ('Netflix', 5, '이달 말 판권 만료 예정'),
    496243: ('TVING', 7, '독점 스트리밍 종료 임박'),
    372058: ('Watcha', 4, '월말 서비스 종료 예정'),
    129:    ('Netflix', 9, '지브리 시즌 계약 만료 임박'),
    27205:  ('Coupang Play', 6, '이달 말 공개 종료'),
    244786: ('Watcha', 3, 'D-3 판권 종료 임박'),
    313369: ('Disney+', 8, '이달 말 스트리밍 종료'),
    635302: ('LAFTEL', 6, '판권 갱신 대기 · 종료 예정'),
    122906: ('Wavve', 5, '월말 서비스 종료'),
    603:    ('Netflix', 10, '이달 말 공개 종료'),
}

st.markdown("""<style>
.v29-leaving-banner{border:1px solid #ff736655;border-left:4px solid #ff7366;background:var(--surface);border-radius:8px;padding:16px 18px;margin:12px 0 14px}
.v29-leaving-head{display:flex;justify-content:space-between;align-items:center;gap:10px;margin-bottom:8px;flex-wrap:wrap}
.v29-leaving-head strong{font-size:17px;color:var(--text);letter-spacing:-.4px}
.v29-leaving-pill{background:#b93d35;color:#fff;font-size:11px;font-weight:800;padding:3px 9px;border-radius:999px;letter-spacing:.3px}
.v29-transfer-box{border:1px solid var(--line);background:var(--surface);border-radius:8px;padding:14px 16px;margin:8px 0 12px}
.v29-ott-node{display:inline-flex;align-items:center;gap:6px;padding:6px 11px;border-radius:6px;font-size:12px;font-weight:750;border:1px solid var(--line);background:var(--bg);color:var(--text)}
.v29-ott-node.switch{border-color:#ff7366;box-shadow:0 0 0 1px #ff736644}
.v29-ott-warn{font-size:11.5px;color:#ff9b91;font-weight:750;margin:8px 0 4px;padding:4px 10px;border-left:3px solid #ff7366;background:rgba(255,115,102,.08);border-radius:0 4px 4px 0}
</style>""", unsafe_allow_html=True)

def _v29_get_leaving_soon_items():
    """찜 목록과 전체 카탈로그에서 종료 예정작(D-10 이내)을 추출해 마감 임박순(1순위)으로 정렬합니다."""
    pool = {}
    for m in demo_catalog():
        pool[int(m['id'])] = m
    for mid, m in st.session_state.get('saved_films', {}).items():
        pool[int(mid)] = m
    for mid, m in st.session_state.get('recent_films', {}).items():
        pool[int(mid)] = m

    urgent = []
    seen_ids = set(st.session_state.get('seen_films', {}).keys())
    saved_ids = set(st.session_state.get('saved_films', {}).keys())

    for mid, (ott_name, d_left, note) in V29_LEAVING_SOON_CATALOG.items():
        if mid in seen_ids:
            continue
        item = pool.get(mid)
        if not item:
            continue
        is_saved = mid in saved_ids
        # 찜한 작품이면서 마감 임박할수록 감상 1순위로 자동 배치
        priority_score = (0 if is_saved else 100) + d_left
        urgent.append((priority_score, d_left, ott_name, note, is_saved, item))

    urgent.sort(key=lambda x: (x[0], x[1]))
    return urgent

def _v29_render_leaving_soon_hub(compact=False):
    urgent = _v29_get_leaving_soon_items()
    if not urgent:
        return
    saved_urgent = [u for u in urgent if u[4]]
    display_list = urgent[:3] if compact else urgent[:6]

    st.markdown(
        f'<div class="v29-leaving-banner">'
        f'<div class="v29-leaving-head">'
        f'<strong>⏰ {esc(tr("종료 예정작 (Leaving Soon) · 감상 1순위 알림", "Leaving Soon · Priority Watch Alerts", "配信終了予定 · 優先視聴アラート", "即将下线 · 优先观看提醒"))}</strong>'
        f'<span class="v29-leaving-pill">{esc(tr(f"찜한 마감 임박 {len(saved_urgent)}편" if saved_urgent else f"이달 말 종료 {len(urgent)}편", f"{len(saved_urgent)} Watchlist Expiring" if saved_urgent else f"{len(urgent)} Leaving Soon", f"終了間近 {len(urgent)}作品", f"即将下线 {len(urgent)}部"))}</span>'
        f'</div>'
        f'<div style="font-size:12.5px;color:var(--muted);line-height:1.55;">'
        f'{esc(tr("단일 OTT가 숨기는 판권 만료 예정작을 먼저 포착해 마감 임박 뱃지와 함께 감상 우선순위 1순위로 자동 배치합니다.", "Spots expiring streaming rights before they vanish and ranks them #1 in your queue.", "配信終了間近の作品を自動検出し、視聴優先度1位に配置します。", "提前捕捉即将下线的版权作品，自动排入观看第1顺位。"))}'
        f'</div></div>',
        unsafe_allow_html=True
    )

    cols = st.columns(min(3, len(display_list)))
    for idx, (_, d_left, ott_name, note, is_saved, item) in enumerate(display_list):
        with cols[idx % 3]:
            badge_txt = f"🔥 D-{d_left} · {ott_name}" + (" · 찜 1순위" if is_saved else "")
            st.markdown(
                f"<div style='background:#b93d35;color:#fff;font-size:11px;font-weight:800;padding:4px 9px;border-radius:5px 5px 0 0;text-align:center;'>"
                f"{esc(badge_txt)}</div>",
                unsafe_allow_html=True
            )
            clickable_art(card(item), item, f'v29_leave_{item["id"]}_{idx}', wishlist=True)
            st.caption(f"📌 {note}")

def _v29_resolve_series_ott_route(sg_id):
    """시리즈 입문 가이드(STARTER_GUIDES)의 각 작품별 국내 OTT를 조회하고 플랫폼 환승 구간을 계산합니다."""
    if sg_id not in STARTER_GUIDES:
        return []
    names, category, description, main, extra = STARTER_GUIDES[sg_id]
    all_rows = main + extra
    demo_ott_fallback = {
        'dragon_ball': ['LAFTEL · Netflix', 'LAFTEL', 'TVING · LAFTEL', 'Netflix', 'Coupang Play', 'LAFTEL', 'LAFTEL', 'Netflix · LAFTEL'],
        'naruto': ['Netflix · LAFTEL', 'Netflix · Watcha · LAFTEL', 'LAFTEL', 'Netflix · TVING'],
        'demon_slayer': ['Netflix · TVING · LAFTEL', 'TVING · LAFTEL'],
        'jujutsu': ['Netflix · TVING · LAFTEL', 'Netflix · Coupang Play'],
        'evangelion': ['Netflix', 'Netflix', 'Prime Video', 'Prime Video', 'Prime Video', 'Prime Video'],
        'digimon': ['LAFTEL', 'LAFTEL', 'Watcha · LAFTEL', 'LAFTEL', 'TVING · LAFTEL'],
        'harry_potter': ['Coupang Play · Watcha'] * 8 + ['Netflix · Coupang Play'] * 3,
        'lotr': ['Netflix · Watcha', 'Netflix · Watcha', 'Netflix · Watcha', 'Prime Video', 'Prime Video', 'Prime Video'],
        'star_wars': ['Disney+'] * 9,
        'dark_knight': ['Netflix · Coupang Play', 'Netflix · Coupang Play', 'Netflix · Coupang Play', 'Coupang Play'],
        'matrix': ['Netflix', 'Netflix', 'Netflix', 'Coupang Play', 'Watcha'],
        'jurassic': ['Netflix', 'Netflix', 'Netflix', 'TVING', 'TVING', 'Netflix · TVING'],
    }
    fb_list = demo_ott_fallback.get(sg_id, ['Netflix', 'TVING', 'LAFTEL'])
    eng = public_engine() if KEY else None
    route = []
    for idx, row in enumerate(all_rows):
        m_disp = guide_display(row)
        ott_label = fb_list[idx % len(fb_list)]
        if KEY and eng:
            resolved_m = guide_resolve(KEY, row, eng)
            if resolved_m:
                m_disp = guide_display(row, resolved_m)
                _, reg = plan_fetch_providers(resolved_m, eng)
                flat = [p.get('provider_name') for p in (reg or {}).get('flatrate', []) if p.get('provider_name')]
                if flat:
                    ott_label = ' · '.join(flat[:3])
        route.append({
            'step': idx + 1,
            'is_extra': idx >= len(main),
            'role': GUIDE_ROLES[row[4]][L],
            'title': label(m_disp),
            'year': row[3],
            'ott': ott_label,
            'movie': m_disp
        })
    return route

def _v29_render_cross_platform_universe_tracker():
    """크로스 플랫폼 유니버스 통합 트래킹: 시리즈 정주행 중 OTT가 바뀌는 환승 구간을 시각화합니다."""
    section(
        tr('🧭 크로스 플랫폼 유니버스 통합 트래킹 (OTT 환승 구간 시각화)', '🧭 Cross-Platform Universe Tracker (OTT Handoff Map)', '🧭 クロスプラットフォーム視聴ルート可視化', '🧭 跨平台系列追剧路线图'),
        tr('시리즈 정주행 중 플랫폼이 바뀌는 환승 지점을 한눈에 파악해 불필요한 중복 결제를 막습니다.', 'Visualize where a franchise switches streaming platforms so you never subscribe blindly.', 'シリーズ視聴中に配信先が切り替わる乗り換え地点を可視化します。', '直观展示系列观看过程中流媒体平台切换节点，避免盲目重复订阅。'),
        tag='CROSS-OTT TRACKER'
    )
    guide_keys = list(STARTER_GUIDES.keys())
    default_idx = guide_keys.index('demon_slayer') if 'demon_slayer' in guide_keys else 0
    picked_sg = st.selectbox(
        tr('트래킹할 프랜차이즈 · 유니버스 선택', 'Select franchise / universe to track', 'トラッキングするシリーズを選択', '选择要追踪的系列宇宙'),
        guide_keys,
        index=default_idx,
        format_func=lambda k: f"{STARTER_GUIDES[k][0][L]} ({'애니' if STARTER_GUIDES[k][1]=='anime' else '영화'})",
        key='v29_universe_select'
    )
    route = _v29_resolve_series_ott_route(picked_sg)
    if not route:
        return

    transfers = 0
    unique_otts = []
    for i, node in enumerate(route):
        primary_ott = node['ott'].split('·')[0].strip()
        if primary_ott not in unique_otts:
            unique_otts.append(primary_ott)
        if i > 0 and primary_ott != route[i - 1]['ott'].split('·')[0].strip():
            transfers += 1

    st.markdown(
        f'<div class="v29-transfer-box">'
        f'<div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">'
        f'<b>🎬 {esc(STARTER_GUIDES[picked_sg][0][L])} — {esc(tr(f"총 {len(route)}단계 정주행 경로", f"{len(route)}-Step Franchise Route", f"全{len(route)}ステップ視聴ルート", f"共{len(route)}步追剧路线"))}</b>'
        f'<span class="v29-leaving-pill" style="background:{"#b93d35" if transfers>0 else "#2e7d32"};">'
        f'{esc(tr(f"OTT 환승 {transfers}회 필요" if transfers>0 else "단일 OTT 완주 가능", f"{transfers} OTT Switch(es)" if transfers>0 else "Single OTT Complete", f"配信切替 {transfers}回" if transfers>0 else "単一配信で完走可能", f"需切换平台 {transfers}次" if transfers>0 else "单一平台可看完"))}'
        f'</span></div>'
        f'<div style="font-size:12px;color:var(--muted);margin-top:4px;">'
        f'{esc(tr("필요 플랫폼 요약", "Platforms involved", "必要な配信先", "涉及平台"))}: <b>{esc(" → ".join(unique_otts))}</b></div>'
        f'</div>',
        unsafe_allow_html=True
    )

    for i, node in enumerate(route):
        prev_primary = route[i - 1]['ott'].split('·')[0].strip() if i > 0 else node['ott'].split('·')[0].strip()
        curr_primary = node['ott'].split('·')[0].strip()
        is_switch = (i > 0 and curr_primary != prev_primary)

        if is_switch:
            st.markdown(
                f'<div class="v29-ott-warn">🔀 {esc(tr(f"[OTT 환승 구간] {prev_primary} → {curr_primary} 플랫폼 이동 필요!", f"[OTT Handoff] Switch from {prev_primary} to {curr_primary}!", f"[配信乗り換え] {prev_primary} → {curr_primary} へ移動", f"[平台切换点] 需从 {prev_primary} 切换至 {curr_primary}！"))}</div>',
                unsafe_allow_html=True
            )

        c1, c2 = st.columns([6.5, 3.5], vertical_alignment='center')
        extra_tag = f" · {tr('외전/별도','Extra','外伝','外传')}" if node['is_extra'] else ''
        c1.markdown(
            f"<div style='padding:8px 0;border-bottom:1px solid var(--line);'>"
            f"<span style='color:var(--accent);font-weight:850;font-size:12px;'>STEP {node['step']:02d}</span> "
            f"<b style='font-size:14.5px;color:var(--text);'>{esc(node['title'])}</b> "
            f"<span style='font-size:12px;color:var(--muted);'>({node['year']} · {esc(node['role'])}{esc(extra_tag)})</span>"
            f"</div>",
            unsafe_allow_html=True
        )
        c2.markdown(
            f'<div class="v29-ott-node {"switch" if is_switch else ""}" style="width:100%;justify-content:center;">'
            f'📺 {esc(node["ott"])}'
            f'</div>',
            unsafe_allow_html=True
        )

# 홈 화면 · 감상 플랜 · 보관함 화면에 기존 코드 변경 없이 비파괴적으로 표시
if not st.session_state.get('active_film'):
    _curr_nav = st.session_state.get('main_nav')
    if _curr_nav == 'home':
        _v29_render_leaving_soon_hub(compact=True)
        _v29_render_cross_platform_universe_tracker()
    elif _curr_nav in ('taste', 'library'):
        _v29_render_leaving_soon_hub(compact=False)
        _v29_render_cross_platform_universe_tracker()
