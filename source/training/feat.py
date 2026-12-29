import sys,glob,pickle,numpy as np,os
sys.path.insert(0,'/home/claude/jarvis')
from backend.wake_model import WakeModel,STACK
from scipy.signal import fftconvolve
from multiprocessing import Pool
HOLD=lambda d,s:('SA_dii' in d) or ('gilles' in d) or ('fahrettin' in d) or ('ganji' in d) or ('northern' in d) or any(k in d for k in('libritts','vctk','l2arctic','arctic')) and s%5==0
def aug(a,rng):
    a=a.astype(np.float32)
    if rng.random()<.5:
        f=rng.uniform(.88,1.14);n=int(len(a)/f);a=np.interp(np.arange(n)*f,np.arange(len(a)),a)
    if rng.random()<.5:
        t=rng.uniform(.05,.45);L=int(16000*t);ir=rng.normal(0,1,L)*np.exp(-6*np.arange(L)/L);ir[0]=0;ir*=rng.uniform(.1,.7)/np.sqrt((ir**2).sum());n=len(a);a=a+fftconvolve(a,ir)[:n]
    if rng.random()<.3: a=np.convolve(a,np.ones(3)/3,'same')
    return a/np.abs(a).max()*rng.uniform(1500,24000)
def noise(n,rng):
    w=rng.normal(0,1,n)
    k=rng.integers(3)
    if k==1:w=np.convolve(w,np.ones(12)/12,'same')
    if k==2:w=w*.3+sum(np.sin(np.arange(n)*2*np.pi*f/16000) for f in rng.uniform(50,900,3))*.4
    return w/np.sqrt((w**2).mean()+1e-9)
def main(f):
    rng=np.random.default_rng(abs(hash(f))%2**31);M=WakeModel();D=pickle.load(open(f,'rb'))
    negs=[a for k,*_,a in D if k!='pos'];X=[];Y=[];H=[];clips=[]
    few=len({r[2] for r in D})<=2
    for kind,d,s,text,a in D:
        h=HOLD(d,s);pos=kind=='pos'
        for _ in range((3 if few else 2) if pos else (2 if kind=='hard' else 1)):
            w=aug(a,rng);pre=rng.integers(16000,22000);
            parts=[np.zeros(pre)];st=pre
            if (pos or kind=='hard') and rng.random()<.25:
                p=aug(negs[rng.integers(len(negs))],rng)[-24000:]*rng.uniform(.6,1);parts.append(p);parts.append(np.zeros(rng.integers(0,3000)));st=sum(map(len,parts))
            parts.append(w);end=st+len(w)
            if rng.random()<.55:
                parts.append(np.zeros(rng.integers(0,4000)));parts.append(aug(negs[rng.integers(len(negs))],rng)[:20000])
            parts.append(np.zeros(4800));x=np.concatenate(parts)
            rms=np.sqrt((w**2).mean());x=x+noise(len(x),rng)*rms*10**(-rng.uniform(5,38)/20)
            x=np.clip(x,-32767,32767).astype(np.int16)
            E=M.embeddings(x);W=M.windows(E)
            if not len(W):continue
            # end sample of each window
            e=((np.arange(len(W))+STACK-1)*8+76)*160+240
            if pos:
                m=(e>=end-900)&(e<=end+3900);far=(e<end-7000)|(e>end+14000)
                X.append(W[m]);Y.append(np.ones(m.sum()));H.append(np.full(m.sum(),h))
                idx=np.where(far)[0];idx=rng.permutation(idx)[:4];X.append(W[idx]);Y.append(np.zeros(len(idx)));H.append(np.full(len(idx),h))
            else:
                idx=np.arange(len(W)) if kind=='hard' else rng.permutation(len(W))[:22]
                X.append(W[idx]);Y.append(np.zeros(len(idx)));H.append(np.full(len(idx),h))
            if h: clips.append((pos,d,text,x))
    np.savez('feat_'+os.path.basename(f)[4:-4]+'.npz',X=np.concatenate(X).astype(np.float16),Y=np.concatenate(Y).astype(np.int8),H=np.concatenate(H));pickle.dump(clips,open('clips_'+os.path.basename(f),'wb'));return f,len(D)
if __name__=='__main__':
    with Pool(2) as p:
        for r in p.imap_unordered(main,[f for f in sorted(glob.glob('out_*.pkl')) if not os.path.exists('feat_'+f[4:-4]+'.npz')]):print(r,flush=True)
