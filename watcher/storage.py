import json
import os
import sqlite3
import threading
import time
from contextlib import contextmanager


class Store:
    def __init__(self, path):
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        self.path, self.lock = path, threading.Lock()
        with self._db() as db:
            db.execute("CREATE TABLE IF NOT EXISTS listings (provider TEXT, external_id TEXT, data TEXT, eligible INTEGER, first_seen INTEGER, last_seen INTEGER, alerted INTEGER DEFAULT 0, PRIMARY KEY(provider, external_id))")
            db.execute("CREATE TABLE IF NOT EXISTS runs (started INTEGER, finished INTEGER, found INTEGER, error TEXT)")
            db.execute("CREATE TABLE IF NOT EXISTS provider_runs (started INTEGER, provider TEXT, enabled INTEGER, seen INTEGER, error TEXT)")
            self._migrate_provider_ids(db)

    def _migrate_provider_ids(self, db):
        aliases={"Bonanza":"bonanza.com","Craigslist":"craigslist.org","OfferUp":"offerup.com",
                 "Poshmark":"poshmark.com","Mercari":"mercari.com","Facebook Marketplace":"facebook.com",
                 "Nextdoor":"nextdoor.com","ShopGoodwill":"shopgoodwill.com","PublicSurplus":"publicsurplus.com",
                 "AllSurplus":"allsurplus.com","GovDeals":"govdeals.com","HiBid":"hibid.com",
                 "EstateSales.net":"estatesales.net","Proxibid":"proxibid.com","LiveAuctioneers":"liveauctioneers.com",
                 "PropertyRoom":"propertyroom.com","KEH":"keh.com","B&H Used":"bhphotovideo.com",
                 "Adorama Used":"adorama.com","MPB":"mpb.com","UsedPhotoPro":"usedphotopro.com",
                 "GearFocus":"gearfocus.com","Reddit PhotoMarket":"reddit.com"}
        rows=db.execute("SELECT provider,external_id,data,first_seen,last_seen,alerted FROM listings").fetchall()
        for provider,external_id,raw,first,last,alerted in rows:
            data=json.loads(raw); canonical=aliases.get(provider)
            if provider == "Web discovery": canonical=aliases.get(data.get("provider"), data.get("provider"))
            if not canonical or canonical == provider: continue
            data["provider"]=canonical
            target=db.execute("SELECT first_seen,last_seen,alerted FROM listings WHERE provider=? AND external_id=?",(canonical,external_id)).fetchone()
            if target:
                db.execute("UPDATE listings SET first_seen=?,last_seen=?,alerted=? WHERE provider=? AND external_id=?",
                           (min(first,target[0]),max(last,target[1]),int(bool(alerted or target[2])),canonical,external_id))
                db.execute("DELETE FROM listings WHERE provider=? AND external_id=?",(provider,external_id))
            else:
                db.execute("UPDATE listings SET provider=?,data=?,eligible=0 WHERE provider=? AND external_id=?",
                           (canonical,json.dumps(data),provider,external_id))

    @contextmanager
    def _db(self):
        db = sqlite3.connect(self.path)
        try:
            with db:
                yield db
        finally:
            db.close()
    def save(self, item, ok):
        now = int(time.time()); payload = json.dumps(item.as_dict())
        with self.lock, self._db() as db:
            old = db.execute("SELECT alerted FROM listings WHERE provider=? AND external_id=?", (item.provider, item.external_id)).fetchone()
            db.execute("INSERT INTO listings VALUES(?,?,?,?,?,?,0) ON CONFLICT(provider,external_id) DO UPDATE SET data=excluded.data,eligible=excluded.eligible,last_seen=excluded.last_seen", (item.provider,item.external_id,payload,int(ok),now,now))
            # Retry eligible listings whose prior alert failed, while permanently
            # suppressing duplicates once mark_alerted() commits successfully.
            return bool(ok and (old is None or not old[0]))
    def mark_alerted(self, items):
        with self.lock, self._db() as db:
            db.executemany("UPDATE listings SET alerted=1 WHERE provider=? AND external_id=?", [(x.provider,x.external_id) for x in items])
    def recent(self, limit=100):
        with self._db() as db:
            rows=db.execute("SELECT data,eligible,first_seen,alerted FROM listings ORDER BY first_seen DESC LIMIT ?",(limit,)).fetchall()
        return [dict(json.loads(d), eligible=bool(e), first_seen=f, alerted=bool(a)) for d,e,f,a in rows]
    def run(self, started, found, error=""):
        with self._db() as db: db.execute("INSERT INTO runs VALUES(?,?,?,?)",(started,int(time.time()),found,error))
    def provider_run(self, started, provider, enabled, seen=0, error=""):
        with self._db() as db:
            db.execute("INSERT INTO provider_runs VALUES(?,?,?,?,?)", (started,provider,int(enabled),seen,error))
    def provider_status(self):
        with self._db() as db:
            rows=db.execute("SELECT p.started,p.provider,p.enabled,p.seen,p.error FROM provider_runs p JOIN (SELECT provider,MAX(started) started FROM provider_runs GROUP BY provider) x ON x.provider=p.provider AND x.started=p.started ORDER BY p.provider").fetchall()
        return [dict(started=r[0],provider=r[1],enabled=bool(r[2]),seen=r[3],error=r[4]) for r in rows]
    def last_run(self):
        with self._db() as db: row=db.execute("SELECT started,finished,found,error FROM runs ORDER BY started DESC LIMIT 1").fetchone()
        return row
