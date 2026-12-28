"""The elkhound's fur-card atlas: 8 columns x 8 rows of locks. Row = coat class, column = variant. -> Data/Photoreal/Animals/T_Elkhound_Fur_*.png"""
import os,sys,numpy as np
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,HERE); import strands as S
OUT=os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(HERE))),'Data/Photoreal/Animals'); os.makedirs(OUT,exist_ok=True)
cream=(.72,.61,.445); pale=(.78,.70,.57); grey=(.30,.252,.195); mid=(.145,.121,.095); blk=(.032,.026,.021); smoke=(.085,.071,.057); root=(.42,.365,.29); tan=(.50,.385,.255)
base=dict(n_guard=80,n_under=130,w=2.3,wu=1.6,clumps=6,clump=.36,occ0=.76,deep=.72,wave=2.0,waves=1.3,uwave=2.2,uwaves=3.,lmin=.62,lmax=.98,under_len=.66)
C=[ # coat classes, top hair banded like the breed's: pale root, dark band and tip
 dict(guard=[(0,mid),(.25,(.34,.30,.245)),(.42,(.27,.24,.20)),(.60,blk),(1,blk)],under=[(0,mid),(1,(.20,.18,.15))],under_len=.52,band_jit=.13),                     # 0 saddle: black-tipped over silver
 dict(guard=[(0,root),(.35,(.54,.465,.36)),(.58,(.42,.37,.295)),(.80,mid),(1,smoke)],under=[(0,root),(1,(.42,.37,.30))],under_len=.58,band_jit=.14),                   # 1 flank: shorter dark tips
 dict(guard=[(0,root),(.30,pale),(1,cream)],under=[(0,root),(1,pale)]),                                         # 2 cream: harness band, breeches, tail, belly
 dict(guard=[(0,root),(.35,cream),(.80,cream),(.93,grey),(1,mid)],under=[(0,root),(1,cream)],tint=.14),          # 3 ruff: cream, faint grey tips
 dict(guard=[(0,smoke),(.5,blk),(1,blk)],under=[(0,mid),(1,smoke)],tint=.25),                                   # 4 black: saddle's core, tail's inner side
 dict(guard=[(0,mid),(.35,grey),(.62,grey),(.85,smoke),(1,smoke)],under=[(0,mid),(1,grey)],n_guard=95,n_under=110,clumps=9,clump=.18,w=2.7,lmin=.42,wave=1.,uwave=1.,occ0=.86,deep=.8,tint=.28,lean=.09),   # 5 face grey, short
 dict(guard=[(0,smoke),(.5,blk),(1,blk)],under=[(0,smoke),(1,blk)],n_guard=95,n_under=110,clumps=9,clump=.18,w=2.7,lmin=.42,wave=1.,uwave=1.,tint=.35,occ0=.86,deep=.8,lean=.09),  # 6 mask black, short
 dict(guard=[(0,cream),(.4,cream),(1,pale)],under=[(0,cream),(1,cream)],n_guard=95,n_under=100,clumps=8,clump=.22,w=2.7,lmin=.42,wave=1.,uwave=1.,occ0=.88,deep=.76,tint=.2,lean=.08)]        # 7 legs: short cream
cl=[]
for r in range(8):
    for q in range(8):
        c=dict(base,**C[r])
        if q>=6: c.update(n_guard=int(c['n_guard']*.35),n_under=int(c['n_under']*.10),clumps=3,lmin=.7,clump=.35,stray=.35)     # the last two columns: sparse flyaway hairs for the silhouette
        cl.append(c)
S.atlas(cl,8,8,256,512,os.path.join(OUT,'T_Elkhound_Fur'),seed=3)
