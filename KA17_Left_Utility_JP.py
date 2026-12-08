#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""KA17 V2.25 左側の聴感上の無音化用。許可する書き込みは中央と96のみ。"""
import argparse
import datetime
import json
import time
from pathlib import Path

VID, PID, SIZE = 0x2972, 0x0093, 33
CENTER = bytes((0, 0))
QUIET = bytes((0, 96))
ALLOWED = (CENTER, QUIET)


def crc8(data):
    c = 0
    for b in data:
        c ^= b
        for _ in range(8):
            c = (c >> 1) ^ (0x8c if c & 1 else 0)
    return c


def frame(seq, value=None, cmd=7):
    if value is None:
        if cmd not in (7, 0x18):
            raise ValueError('未許可の読み取り命令')
        hdr, data = b'\xbb\x0b', b''
    else:
        if cmd != 7 or value not in ALLOWED:
            raise ValueError('未許可の書き込み値')
        hdr, data = b'\xaa\x0a', value
    body = hdr + seq.to_bytes(2, 'big') + bytes([cmd, len(data)]) + data
    return (b'\x01' + body + bytes([crc8(body), 0xee])).ljust(SIZE, b'\0')


def parse(raw, cmd):
    raw = bytes(raw)
    if raw.startswith(b'\x01\xbb\x0b'):
        raw = raw[1:]
    n = 2 if cmd == 7 else 1
    if (len(raw) < 8+n or raw[:2] != b'\xbb\x0b' or raw[4] != cmd
            or raw[5] != n or raw[6+n:8+n] != b'\x00\xee'):
        return None
    return raw[6:6+n]


def self_test():
    assert crc8(b'123456789') == 0xa1
    vectors = [(0,None,0x18,'01 bb 0b 00 00 18 00 15 ee'),
               (2,None,7,'01 bb 0b 00 02 07 00 ae ee'),
               (3,None,7,'01 bb 0b 00 03 07 00 05 ee'),
               (8,CENTER,7,'01 aa 0a 00 08 07 02 00 00 ea ee')]
    for seq,val,cmd,expected in vectors:
        assert frame(seq,val,cmd) == bytes.fromhex(expected).ljust(SIZE,b'\0')
    for val in ALLOWED:
        assert parse(b'\x01\xbb\x0b\x00\x00\x07\x02'+val+b'\x00\xee',7)==val
    assert parse(bytes(33),7) is None
    for val in (bytes((0,6)), bytes((96,0)), bytes((0,120)), bytes((0,255)), bytes((1,96))):
        try: frame(0,val)
        except ValueError: pass
        else: raise AssertionError('書き込み制限')
    packet=frame(10,QUIET)
    assert len(packet)==SIZE and packet[5:9]==bytes((7,2,0,96))
    assert packet[9]==crc8(packet[1:9]) and packet[10]==0xee
    print('事前自己検査：合格（CRC・通信フレーム・書き込み制限）', flush=True)



class Session:
    def __init__(self, device, log):
        self.d, self.log, self.seq = device, log, 0
        self.dirty = False

    def send(self, value=None, cmd=7):
        time.sleep(.25)
        p = frame(self.seq, value, cmd)
        self.seq = (self.seq+1)%65536
        self.log('tx', hex=p.hex(' '), mode='GET' if value is None else 'SET')
        n = self.d.write(p)
        if n != len(p): raise RuntimeError(f'HID送信が不完全です：{n}バイト')

    def drain(self, seconds=.1):
        end = time.monotonic()+seconds
        while time.monotonic()<end:
            raw = bytes(self.d.read(SIZE,max(1,int((end-time.monotonic())*1000))))
            if not raw: break
            self.log('rx_before_get', hex=raw.hex(' '))

    def get(self, cmd=7):
        self.drain(); self.send(cmd=cmd)
        end=time.monotonic()+2.5
        while time.monotonic()<end:
            raw=bytes(self.d.read(SIZE,max(1,int((end-time.monotonic())*1000))))
            if not raw: break
            self.log('rx',hex=raw.hex(' '))
            val=parse(raw,cmd)
            if val is not None:
                self.log('get_result',cmd=cmd,value=val.hex(' '))
                return val
        raise RuntimeError(f'読み取りタイムアウト（命令0x{cmd:02X}）')

    def set_checked(self,val):
        self.dirty=True
        self.send(val); self.drain(.5)
        result=self.get()
        self.log('comparison',requested=val.hex(' '),readback=result.hex(' '),match=result==val)
        if result!=val:
            raise RuntimeError(f'設定値不一致：要求 {val.hex(" ")} / 応答 {result.hex(" ")}')
        if val==CENTER: self.dirty=False
        print(f'設定確認：{val.hex(" ").upper()}（読み戻し一致）',flush=True)




def main():
    ap=argparse.ArgumentParser(description='KA17 V2.25 左側減衰の適用・解除')
    ap.add_argument('action', nargs='?', choices=('status','apply','restore'), default='status',
                    help='status: 読み取りのみ / apply: 左側減衰96 / restore: 中央')
    ap.add_argument('--self-test', action='store_true')
    args=ap.parse_args()
    self_test()
    if args.self_test: return 0
    try: import hid
    except ImportError:
        print('KA17_ENV の Python で起動してください。'); return 1
    logpath=Path(__file__).resolve().parent/('KA17_Left_Utility_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f')+'.jsonl')
    def log(event,**kw):
        with logpath.open('a',encoding='utf-8') as f:
            f.write(json.dumps(dict(time=datetime.datetime.now().isoformat(timespec='milliseconds'),event=event,**kw),ensure_ascii=False)+'\n')
    d=hid.device()
    s=Session(d,log)
    opened=False
    attempted=False
    original=None
    try:
        print('KA17 V2.25 左側減衰ユーティリティ')
        print('FIIO Controlを閉じ、ADV-L/Rメニューを開かないでください。')
        rows=[]
        for r in hid.enumerate(VID,PID):
            p=r['path']; name=p.decode('utf-8','replace') if isinstance(p,bytes) else str(p)
            if '&mi_04&col01' in name.lower() and r.get('usage_page')==1 and r.get('usage')==0:
                rows.append(r)
        if len(rows)!=1: raise RuntimeError('対象HIDが1台だけ必要です。')
        rev=rows[0].get('release_number')
        log('device',release_number=rev)
        if rev!=0x0225: raise RuntimeError(f'対象外のUSB機器リビジョン：{rev!r}')
        d.open_path(rows[0]['path']); opened=True
        if s.get(0x18)!=b'\x0a': raise RuntimeError('識別応答が想定外です。')
        original=s.get()
        log('original',value=original.hex(' '),action=args.action)
        print(f'現在の設定：{original.hex(" ").upper()}')
        if args.action=='status':
            print('読み取りのみ。設定は変更していません。')
            return 0
        target=QUIET if args.action=='apply' else CENTER
        if original==target:
            print('既に指定の設定です。書き込みは不要です。')
            return 0
        if args.action=='apply' and original!=CENTER:
            raise RuntimeError('中央以外からの適用は行いません。先に restore で中央へ戻してください。')
        print('本体ファームウェアがV2.25であることを確認してください。')
        print('再生停止、LOWゲイン・最低音量、ヘッドホン取り外しが必要です。')
        if args.action=='apply':
            print('左だけ設定96へ変更します。理論上は追加-48dBですが、完全ミュートではありません。')
            print('純正メニュー範囲外の設定で、メーカーの動作保証はありません。')
            print('設定が不揮発性メモリに残る可能性があります。適用中はADV-L/Rメニューを開かないでください。')
        else:
            print('左右のバランスを中央へ戻します。左側の音量が復帰するので注意してください。')
        token='APPLY' if args.action=='apply' else 'RESTORE'
        if input(f'すべて確認済みなら {token}、中止なら Enter > ').strip().upper()!=token:
            print('中止しました。書き込みはありません。')
            return 0
        attempted=True
        s.set_checked(target)
        print('設定変更完了。')
        if args.action=='apply':
            print('設定96のまま終了します。自動復元しません。')
            print('ヘッドホンを接続する前に最低音量を確認し、非装着のまま低音量で左右を確認してください。')
            print('解除する場合は restore を実行してください。')
        else:
            print('中央への復元を確認しました。')
        return 0
    except (Exception,KeyboardInterrupt) as e:
        print('中止：'+(str(e) or 'ユーザーによる中断'))
        try: log('error',reason=repr(e))
        except OSError: pass
        if attempted:
            print('設定変更後の状態が未確認です。再生を止め、ヘッドホンを抜いたままにしてください。')
            print('USB接続が正常になったら restore で中央への復元を試してください。')
        return 1
    finally:
        if opened: d.close()
        print('詳細ログ：'+str(logpath))

if __name__=='__main__':
    raise SystemExit(main())
