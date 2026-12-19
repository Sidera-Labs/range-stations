"""Nightly backup of the range accounts database: a consistent copy (SQLite online backup) into /backups, keeping 14."""
import datetime, glob, os, sqlite3, time

SRC, DIR, KEEP = os.environ.get('DB_PATH', '/data/range.db'), os.environ.get('BACKUP_DIR', '/backups'), int(os.environ.get('BACKUP_KEEP', '14'))

def once():
    if not os.path.exists(SRC): print('no database yet', flush=True); return
    name = os.path.join(DIR, 'range-' + datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M') + '.db')
    src, dst = sqlite3.connect(SRC, timeout=30), sqlite3.connect(name + '.part')
    try: src.backup(dst)
    finally: dst.close(); src.close()
    os.replace(name + '.part', name)
    ok = sqlite3.connect(name).execute('PRAGMA integrity_check').fetchone()[0]
    for old in sorted(glob.glob(os.path.join(DIR, 'range-*.db')))[:-KEEP]: os.remove(old)
    print('backup', os.path.basename(name), os.path.getsize(name), 'bytes', ok, flush=True)

if __name__ == '__main__':
    time.sleep(120)                      # let the API create/migrate the database first
    while True:
        try: once()
        except Exception as e: print('backup failed:', e, flush=True)
        time.sleep(86400)
