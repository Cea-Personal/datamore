"""Synthetic collector regressions; these tests are not strategy or live-data evidence."""
import copy,json,sqlite3
from contextlib import closing
from datetime import UTC,datetime,timedelta
from unittest.mock import MagicMock
import pytest
from codex_trading.models import Symbol
from codex_trading.intelligence.models import FactCategory
from codex_trading.news import (ENDPOINTS,NewsCollector,NewsConfig,NewsSource,
 parse_bls_api,parse_rss,fetch,read_source,BLS_MAX_AGE_SECONDS)
from codex_trading.public_http import PublicSourceError
NOW=datetime(2026,10,26,8,tzinfo=UTC)
BLS=NewsSource(source_id='bls_api',categories=(FactCategory.EMPLOYMENT,FactCategory.INFLATION),symbols=(Symbol.EURUSD,Symbol.XAUUSD,Symbol.BTCUSD))
CRYPTO=NewsSource(source_id='cointelegraph',categories=(FactCategory.CRYPTO,FactCategory.NEWS,FactCategory.SENTIMENT),symbols=(Symbol.BTCUSD,))
def api():
 return {'status':'REQUEST_SUCCEEDED','message':[],'Results':{'series':[
  {'seriesID':key,'data':[{'year':'2026','period':'M09','value':value,'footnotes':[{'code':'P','text':'preliminary'}]},
   {'year':'2026','period':'M08','value':'100','footnotes':[]}]} for key,value in [('CES0000000001','150000'),('CUUR0000SA0','300.1')]]}}
def rss(link='https://cointelegraph.com/news/synthetic?utm_source=rss_feed&utm_medium=rss&utm_campaign=rss_partner_inbound'):
 return f'<rss><channel><item><title>SYNTHETIC_CRYPTO_PUBLICATION</title><link>{link.replace("&","&amp;")}</link><pubDate>Mon, 26 Oct 2026 07:00:00 GMT</pubDate></item></channel></rss>'.encode()
def collector(tmp_path,body=None,sources=(BLS,)):
 clock=[NOW];calls=[];body=body or [api()]
 def transport(url,config):
  calls.append(url)
  return json.dumps(body[0]).encode() if url==ENDPOINTS['bls_api'] else rss()
 cfg=NewsConfig(enabled=True,database=tmp_path/'news.sqlite3',output=tmp_path/'news.json',sources=sources)
 make=lambda:NewsCollector(cfg,transport=transport,clock=lambda:clock[0],lock_directory=tmp_path/'locks')
 return make,clock,calls,body

def test_api_observation_is_not_given_a_release_timestamp():
 articles=parse_bls_api(json.dumps(api()).encode(),NOW)
 assert {a.data_category for a in articles}=={FactCategory.EMPLOYMENT,FactCategory.INFLATION}
 assert all(a.classification=='SOURCE_DATA_OBSERVATION' and a.published_at==NOW for a in articles)
 assert all('release timestamp unavailable' in a.title and '2026-09' in a.title and 'preliminary' in a.title for a in articles)

@pytest.mark.parametrize('change',[
 lambda x:x.update(status='REQUEST_NOT_PROCESSED'),
 lambda x:x.update(message=['daily limit exceeded']),
 lambda x:x['Results']['series'].pop(),
 lambda x:x['Results']['series'][0].update(seriesID='UNREQUESTED_SERIES'),
 lambda x:x['Results']['series'][0].update(data=[]),
 lambda x:x['Results']['series'][0]['data'][0].update(value='NaN'),
 lambda x:x['Results']['series'][0]['data'][0].update(value='-1'),
 lambda x:x['Results']['series'][0]['data'][0].update(period='M13'),
 lambda x:x['Results']['series'][0]['data'][0].update(period='M11'),
 lambda x:[r.update(year='2025') for r in x['Results']['series'][0]['data']],
 lambda x:x['Results']['series'][0]['data'].append(copy.deepcopy(x['Results']['series'][0]['data'][0])),
])
def test_bad_failed_wrong_future_stale_or_nonfinite_api_data_rejected(change):
 d=api();change(d)
 with pytest.raises((ValueError,PublicSourceError)):parse_bls_api(json.dumps(d).encode(),NOW)

def test_hourly_bls_poll_is_independent_of_quarter_hour_news(tmp_path):
 make,clock,calls,_=collector(tmp_path,sources=(BLS,CRYPTO));c=make()
 assert c.collect()=={'bls_api':'OK','cointelegraph':'OK'}
 clock[0]+=timedelta(seconds=901)
 assert c.collect()=={'bls_api':'CACHED_OR_COOLDOWN','cointelegraph':'OK'}
 assert calls.count(ENDPOINTS['bls_api'])==1
 clock[0]=NOW+timedelta(seconds=3600)
 assert make().collect()['bls_api']=='OK'
 assert calls.count(ENDPOINTS['bls_api'])==2

def test_same_data_keeps_first_receipt_but_revisions_and_reversions_are_recorded(tmp_path):
 make,clock,_,body=collector(tmp_path);c=make();c.collect()
 first=c.bundle(NOW).facts
 clock[0]+=timedelta(hours=1);c.collect()
 assert c.bundle(clock[0]).facts==tuple(f.model_copy(update={'valid_until':clock[0]+timedelta(seconds=BLS_MAX_AGE_SECONDS)}) for f in first)
 body[0]['Results']['series'][0]['data'][0]['value']='150010'
 clock[0]+=timedelta(hours=1);c.collect()
 changed=[f for f in c.bundle(clock[0]).facts if f.category==FactCategory.EMPLOYMENT][0]
 assert changed.revision==2 and changed.source.received_at==clock[0]
 body[0]['Results']['series'][0]['data'][0]['value']='150000'
 clock[0]+=timedelta(hours=1);c.collect()
 assert [f for f in c.bundle(clock[0]).facts if f.category==FactCategory.EMPLOYMENT][0].revision==3
 assert c.bundle(NOW).facts==first

def test_hourly_macro_expiry_does_not_extend_news_or_broker_freshness(tmp_path):
 make,_,_,_=collector(tmp_path,sources=(BLS,CRYPTO));c=make();c.collect()
 at=NOW+timedelta(seconds=1801);feeds={f.provider:f for f in c.bundle(at).feeds}
 assert feeds['bls_api'].available and not feeds['cointelegraph'].available
 assert not any(f.available for f in c.bundle(NOW+timedelta(seconds=4500)).feeds)

def test_api_budget_persists_across_restart_and_is_reserved_before_network(tmp_path):
 make,clock,calls,_=collector(tmp_path);c=make()
 with closing(sqlite3.connect(c.config.database)) as db,db:
  db.executemany('INSERT INTO news_api_reservations(source,at) VALUES(?,?)', [('bls_api',(NOW-timedelta(minutes=i)).isoformat()) for i in range(25)])
 assert make().collect()=={'bls_api':'BLS_DAILY_BUDGET_EXHAUSTED'}
 assert not calls
 clock[0]+=timedelta(days=1,seconds=1)
 assert make().collect()=={'bls_api':'OK'}
 assert calls==[ENDPOINTS['bls_api']]

def test_failed_api_call_uses_budget_and_never_reuses_previous_health(tmp_path):
 make,clock,calls,_=collector(tmp_path);c=make();c.collect()
 clock[0]+=timedelta(hours=1)
 def failed(*args):raise OSError('SYNTHETIC_PRIVATE_VALUE')
 c.transport=failed
 assert c.collect()=={'bls_api':'SOURCE_UNAVAILABLE'}
 assert not c.bundle(clock[0]).feeds[0].available
 with closing(sqlite3.connect(c.config.database)) as db:
  assert db.execute('SELECT count(*) FROM news_api_reservations').fetchone()[0]==2
  assert 'SYNTHETIC_PRIVATE_VALUE' not in repr(db.execute('SELECT * FROM news_fetches').fetchall())

def test_crypto_tracking_is_removed_without_relaxing_publisher_link_checks():
 a=parse_rss(rss(),CRYPTO)[0]
 assert a.url=='https://cointelegraph.com/news/synthetic'
 for url in ['https://evil.invalid/news/x','https://cointelegraph.com/news/x?redirect=evil','https://u:p@cointelegraph.com/news/x','http://cointelegraph.com/news/x','https://cointelegraph.com/news/x#fragment']:
  with pytest.raises(ValueError):parse_rss(rss(url),CRYPTO)

def test_api_transport_is_fixed_one_combined_post_without_credentials(monkeypatch):
 observed=[]
 class Response:
  status=200
  def __enter__(self):return self
  def __exit__(self,*args):pass
  def geturl(self):return ENDPOINTS['bls_api']
  def read(self,n):return json.dumps(api()).encode()
 class Opener:
  def open(self,request,timeout):observed.append(request);return Response()
 monkeypatch.setattr('codex_trading.news.urllib.request.build_opener',lambda *args:Opener())
 fetch(ENDPOINTS['bls_api'],NewsConfig())
 assert len(observed)==1 and observed[0].get_method()=='POST'
 assert json.loads(observed[0].data)=={'seriesid':['CES0000000001','CUUR0000SA0']}
 with pytest.raises(PublicSourceError):fetch('https://api.bls.gov/private',NewsConfig())


def test_octa_seconds_label_keeps_a_bounded_interval_and_unrecognized_labels_fail():
 from codex_trading.news import parse_article
 article=parse_article(b'<h1>SYNTHETIC_RECENT_HEADLINE</h1>',ENDPOINTS['octa']+'view/123/',received=NOW,requested=NOW-timedelta(seconds=2),label='31 seconds ago')
 assert article.publication_precision=='INTERVAL'
 assert article.published_at==NOW-timedelta(seconds=34)
 assert article.published_until==NOW-timedelta(seconds=31)
 with pytest.raises(PublicSourceError):
  parse_article(b'<h1>SYNTHETIC_RECENT_HEADLINE</h1>',ENDPOINTS['octa']+'view/123/',received=NOW,label='unknown time')


def test_requested_chrome_headers_do_not_add_cookies_or_allow_redirects(monkeypatch):
 requests=[]
 class Response:
  status=200
  def __enter__(self):return self
  def __exit__(self,*args):pass
  def geturl(self):return ENDPOINTS['bls_jobs']
  def read(self,n):return b'<rss/>'
 class Opener:
  def open(self,req,timeout):requests.append(req);return Response()
 monkeypatch.setattr('codex_trading.news.urllib.request.build_opener',lambda *args:Opener())
 fetch(ENDPOINTS['bls_jobs'],NewsConfig())
 headers={k.lower():v for k,v in requests[0].header_items()}
 assert 'Chrome/' in headers['user-agent'] and 'xml' in headers['accept']
 assert 'cookie' not in headers and 'authorization' not in headers


def test_new_optional_schema_field_does_not_renew_legacy_publication_receipt(tmp_path):
 import hashlib
 source=NewsSource(source_id='fed',categories=(FactCategory.RATES,),symbols=(Symbol.EURUSD,))
 clock=[NOW]
 raw=b'<rss><channel><item><title>SYNTHETIC_LEGACY_PUBLICATION</title><link>https://www.federalreserve.gov/synthetic</link><pubDate>Mon, 26 Oct 2026 07:00:00 GMT</pubDate></item></channel></rss>'
 cfg=NewsConfig(enabled=True,database=tmp_path/'news.sqlite3',output=tmp_path/'news.json',sources=(source,))
 c=NewsCollector(cfg,transport=lambda *args:raw,clock=lambda:clock[0],lock_directory=tmp_path/'locks')
 c.collect()
 with closing(sqlite3.connect(cfg.database)) as db,db:
  payload=json.loads(db.execute('SELECT payload FROM news_articles').fetchone()[0]);payload.pop('data_category')
  legacy=json.dumps(payload,separators=(',',':'));digest=hashlib.sha256(legacy.encode()).hexdigest()
  db.execute('UPDATE news_articles SET digest=?,payload=?',(digest,legacy))
 clock[0]+=timedelta(seconds=901);c.collect()
 with closing(sqlite3.connect(cfg.database)) as db:
  assert db.execute('SELECT count(*) FROM news_articles').fetchone()[0]==1
 fact=c.bundle(clock[0]).facts[0]
 assert fact.revision==1 and fact.source.received_at==NOW and fact.source.record_id==digest
