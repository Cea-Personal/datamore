"""Publisher provenance and rejection boundaries; no broker or execution calls."""
import json, sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta
import pytest
from codex_trading.intelligence.models import FactCategory
from codex_trading.models import Symbol
from codex_trading.news import NewsCollector, NewsConfig, NewsSource, parse_rss
NOW=datetime(2026,10,27,12,tzinfo=UTC)
def source():
 return NewsSource(source_id='fxstreet',categories=(FactCategory.NEWS,FactCategory.FX),symbols=tuple(Symbol))
def rss(link='https://www.fxstreet.com/news/synthetic-update',date='Tue, 27 Oct 2026 11:00:00 GMT'):
 return f'<rss><channel><item><title>SYNTHETIC_PUBLICATION</title><link>{link}</link><pubDate>{date}</pubDate></item></channel></rss>'.encode()
def collector(tmp_path,raw,now=lambda:NOW,src=None):
 return NewsCollector(NewsConfig(enabled=True,database=tmp_path/'news.sqlite3',output=tmp_path/'out.json',sources=(src or source(),)),transport=lambda *_:raw,clock=now,lock_directory=tmp_path/'locks')
def test_news_and_analysis_have_distinct_provenance():
 n=parse_rss(rss(),source())[0];a=parse_rss(rss('https://www.fxstreet.com/analysis/synthetic-outlook'),source())[0]
 assert n.publication_section=='NEWS' and a.publication_section=='ANALYSIS'
 assert a.classification=='SOURCE_PUBLICATION' and a.published_at==NOW-timedelta(hours=1)
 assert a.attribution.startswith('FXStreet;')
@pytest.mark.parametrize('url',['http://www.fxstreet.com/news/test','https://www.fxstreet.com.evil.invalid/news/test','https://user:password@www.fxstreet.com/news/test','https://www.fxstreet.com/news/test?signal=buy','https://www.fxstreet.com/news/test#fragment','https://www.fxstreet.com/education/test'])
def test_unreviewed_links_are_rejected(url):
 with pytest.raises(ValueError):parse_rss(rss(url),source())
def test_commentary_is_publication_not_a_verified_technical_input(tmp_path):
 c=collector(tmp_path,rss('https://www.fxstreet.com/analysis/synthetic-outlook'))
 assert c.collect()=={'fxstreet':'OK'}
 f=c.bundle(NOW).facts[0]
 assert f.source.dataset_id=='public-technical-analysis-commentary' and 'publisher opinion' in f.statement
 assert f.source.received_at==NOW and f.source.observed_at==NOW-timedelta(hours=1)
 assert f.category==FactCategory.NEWS and not hasattr(f,'executable')
def test_future_publication_does_not_create_available_coverage(tmp_path):
 c=collector(tmp_path,rss(date='Tue, 27 Oct 2026 12:00:01 GMT'))
 assert c.collect()=={'fxstreet':'FUTURE_OR_INCONSISTENT_TIMESTAMP'}
 assert not c.bundle(NOW).feeds[0].available and not c.bundle(NOW).facts
def test_repeated_analysis_preserves_first_receipt_and_revision(tmp_path):
 now=[NOW];c=collector(tmp_path,rss('https://www.fxstreet.com/analysis/synthetic-outlook'),lambda:now[0]);c.collect();first=c.bundle(NOW).facts[0]
 now[0]+=timedelta(seconds=901);c.collect();current=c.bundle(now[0]).facts[0]
 assert current.source.received_at==first.source.received_at==NOW
 assert current.revision==first.revision==1 and current.valid_until>first.valid_until
def test_optional_section_does_not_renew_legacy_receipts(tmp_path):
 now=[NOW];s=NewsSource(source_id='fed',categories=(FactCategory.RATES,),symbols=(Symbol.EURUSD,));c=collector(tmp_path,rss('https://www.federalreserve.gov/synthetic'),lambda:now[0],s);c.collect()
 with closing(sqlite3.connect(c.config.database)) as db,db:
  old=json.loads(db.execute('SELECT payload FROM news_articles').fetchone()[0]);old.pop('publication_section',None);db.execute('UPDATE news_articles SET payload=?',(json.dumps(old),))
 now[0]+=timedelta(seconds=901);c.collect()
 with closing(sqlite3.connect(c.config.database)) as db:assert db.execute('SELECT count(*) FROM news_articles').fetchone()[0]==1
 assert c.bundle(now[0]).facts[0].source.received_at==NOW
def test_no_calendar_or_crypto_coverage_claim():
 for categories in [(FactCategory.CALENDAR,),(FactCategory.CRYPTO,),(FactCategory.NEWS,FactCategory.FX,FactCategory.GEOPOLITICAL)]:
  with pytest.raises(ValueError):NewsSource(source_id='fxstreet',categories=categories,symbols=tuple(Symbol))

def test_publisher_crypto_news_route_is_included_without_crypto_coverage_claim():
 a=parse_rss(rss('https://www.fxstreet.com/cryptocurrencies/news/synthetic-bitcoin-outlook'),source())[0]
 assert a.publication_section=='NEWS' and source().categories==(FactCategory.NEWS,FactCategory.FX)

def test_blocked_fxstreet_does_not_claim_coverage_or_hide_a_working_source(tmp_path):
 import urllib.error
 from codex_trading.news import ENDPOINTS
 fed=NewsSource(source_id='fed',categories=(FactCategory.RATES,),symbols=(Symbol.EURUSD,))
 cfg=NewsConfig(enabled=True,database=tmp_path/'news.sqlite3',output=tmp_path/'out.json',sources=(source(),fed))
 def transport(url,*_):
  if url==ENDPOINTS['fxstreet']:raise urllib.error.HTTPError(url,403,'SYNTHETIC_ACCESS_DENIED',{},None)
  return rss('https://www.federalreserve.gov/synthetic-release')
 c=NewsCollector(cfg,transport=transport,clock=lambda:NOW,lock_directory=tmp_path/'locks')
 assert c.collect()=={'fxstreet':'HTTP_403','fed':'OK'}
 bundle=c.bundle(NOW)
 assert {f.provider:f.available for f in bundle.feeds}=={'fxstreet':False,'fed':True}
 assert all(f.source.provider=='fed' for f in bundle.facts)
