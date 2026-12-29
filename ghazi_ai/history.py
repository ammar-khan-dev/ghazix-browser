"""DPAPI user-bound ciphertext. No plaintext search index."""
import json
import sqlite3
from contextlib import closing
import win32crypt


class History:
    def __init__(self,path):
        self.path = path

    def sql(self,statement,args=()):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS chats(id INTEGER PRIMARY KEY, body BLOB NOT NULL)")
            result = db.execute(statement,args)
            return result.fetchall() if result.description else result.lastrowid

    def save(self,key,name,turns):
        data = json.dumps([name,turns]).encode()
        blob = win32crypt.CryptProtectData(data,None,None,None,None,1)
        return self.sql("INSERT OR REPLACE INTO chats VALUES(?,?)",(key,blob))

    def search(self,text=""):
        for key,blob in self.sql("SELECT id,body FROM chats ORDER BY id DESC"):
            data = win32crypt.CryptUnprotectData(blob,None,None,None,1)[1]
            name,turns = json.loads(data)
            if text.casefold() in (name+" "+str(turns)).casefold():
                yield key,name,turns

    def delete(self,key):
        self.sql("DELETE FROM chats WHERE id=?",(key,))

    def clear(self):
        self.sql("DELETE FROM chats")


    def save_note(self,text):
        self.sql("CREATE TABLE IF NOT EXISTS notes(id INTEGER PRIMARY KEY,body BLOB NOT NULL)")
        data = win32crypt.CryptProtectData(text.encode(),None,None,None,None,1)
        return self.sql("INSERT INTO notes(body) VALUES(?)",(data,))

    def notes(self):
        self.sql("CREATE TABLE IF NOT EXISTS notes(id INTEGER PRIMARY KEY,body BLOB NOT NULL)")
        for key,data in self.sql("SELECT id,body FROM notes ORDER BY id DESC"):
            yield key,win32crypt.CryptUnprotectData(data,None,None,None,1)[1].decode()

    def remove_note(self,key):
        self.sql("DELETE FROM notes WHERE id=?",(key,))
