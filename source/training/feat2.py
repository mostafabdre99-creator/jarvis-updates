import sys,pickle,glob,numpy as np
sys.path.insert(0,'/home/claude/jarvis');from backend.wake_model import WakeModel
from feat import aug,noise,HOLD
from multiprocessing import Pool
def f2(f):
    rng=np.random.default_rng(int(f[5:8]));M=WakeModel();X=[];C=[]
    for _,d,s,t,a in pickle.load(open(f,'rb')):
        h=HOLD(d,s);w=aug(a,rng);x=np.concatenate([np.zeros(16000),w,np.zeros(3000)]);x=x+noise(len(x),rng)*np.sqrt((w**2).mean())*10**(-rng.uniform(5,38)/20)
        x=np.clip(x,-32767,32767).astype(np.int16)
        if h: C.append((False,d,t,x))
        else: X.append(M.windows(M.embeddings(x)).astype(np.float16))
    np.save('nf_'+f[5:8]+'.npy',np.concatenate(X) if X else np.zeros((0,768),np.float16));pickle.dump(C,open('nclip_'+f[5:8]+'.pkl','wb'));return f
if __name__=='__main__':
    with Pool(2) as p:
        for r in p.imap_unordered(f2,sorted(glob.glob('out_N9*.pkl'))):print(r,flush=True)
