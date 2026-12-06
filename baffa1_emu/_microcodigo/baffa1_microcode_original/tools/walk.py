import sys; sys.path.insert(0,'/home/claude/tools')
from udec import *
BLANK=tuple(word(0x3fff))
def isblank(a): return tuple(word(a))==BLANK
def succ(a):
    f=decode(a); n=f['next']
    if n==2: return [('FETCH',None)]
    if n==3: return [('IR',None)]
    if n==0: return [('go',a+f['offset'])]
    # branch: false -> +1, true -> +offset
    return [('go',a+1),('go',a+f['offset'])]
def walk(entry):
    """returns reachable set, issues, (min,max) cycles; max=None if loop"""
    seen=set(); issues=[]; stack=[entry]
    while stack:
        a=stack.pop()
        if a in seen: continue
        seen.add(a)
        if isblank(a): issues.append(('BLANK',a)); continue
        for k,t in succ(a):
            if k!='go': continue
            if t//64!=entry//64: issues.append(('CROSS',a,t))
            if t==a and decode(a)['next']==0: issues.append(('SELFLOOP',a))
            stack.append(t)
    # longest/shortest path via DFS w/ cycle detect
    import functools
    sys.setrecursionlimit(10000)
    memo={}; onstack=set(); loop=[False]
    def lp(a):
        if a in memo: return memo[a]
        if a in onstack: loop[0]=True; return (0,0)
        onstack.add(a)
        if isblank(a): r=(1,1)
        else:
            mins=[];maxs=[]
            for k,t in succ(a):
                if k!='go': mins.append(0);maxs.append(0)
                else:
                    m,M=lp(t); mins.append(m);maxs.append(M)
            r=(1+min(mins),1+max(maxs))
        onstack.discard(a); memo[a]=r; return r
    mn,mx=lp(entry)
    return seen,issues,mn,(None if loop[0] else mx)
