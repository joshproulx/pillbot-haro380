"""Deblurring autoencoder: a small U-Net with a residual output, trained to undo synthetic defocus (disk kernel,
radius 1.5-9 px, plus noise) on the training crops. Run from the repo root after make_crops.py:
    python3 ml/deblur.py      -> ml/weights/deblur_ae.pt (about 20 minutes on 2 CPU cores)"""
import glob,cv2,numpy as np,torch,torch.nn as nn,random,json,time,os
from skimage.restoration import wiener, richardson_lucy
from skimage.metrics import peak_signal_noise_ratio as psnr, structural_similarity as ssim
torch.manual_seed(0); random.seed(0); np.random.seed(0)
torch.set_num_threads(2)
HERE=os.path.dirname(os.path.abspath(__file__)); R=os.path.join(HERE,'dataset')
def load(split): 
    fs=sorted(glob.glob(f'{R}/{split}/*/*.jpg')); return fs,[cv2.imread(f)[:,:,::-1].astype(np.float32)/255 for f in fs]
trf,tr=load('train'); vaf,va=load('val'); tef,te=load('test')
def disk(r):
    k=int(np.ceil(r))*2+1; y,x=np.mgrid[:k,:k]-k//2; p=(x*x+y*y<=r*r).astype(np.float32); return p/p.sum()
def blur(img,r,noise=0.01):
    b=cv2.filter2D(img,-1,disk(r),borderType=cv2.BORDER_REFLECT)
    return np.clip(b+np.random.normal(0,noise,b.shape).astype(np.float32),0,1)
class AE(nn.Module):
    def __init__(s):
        super().__init__()
        c=lambda i,o:nn.Sequential(nn.Conv2d(i,o,3,padding=1),nn.ReLU(),nn.Conv2d(o,o,3,padding=1),nn.ReLU())
        s.e1=c(3,32); s.e2=c(32,64); s.e3=c(64,128); s.p=nn.MaxPool2d(2)
        s.u2=nn.ConvTranspose2d(128,64,2,2); s.d2=c(128,64); s.u1=nn.ConvTranspose2d(64,32,2,2); s.d1=c(64,32); s.o=nn.Conv2d(32,3,1)
    def forward(s,x):
        a=s.e1(x); b=s.e2(s.p(a)); c=s.e3(s.p(b))
        d=s.d2(torch.cat([s.u2(c),b],1)); e=s.d1(torch.cat([s.u1(d),a],1))
        return torch.clamp(x+s.o(e),0,1)   # residual: predict the missing detail
def T(a): return torch.from_numpy(np.stack(a)).permute(0,3,1,2)
if __name__=='__main__':
    net=AE(); opt=torch.optim.Adam(net.parameters(),1e-3); lossf=nn.L1Loss()
    data=tr; t0=time.time(); log=[]
    for step in range(1500):
        idx=np.random.randint(0,len(data),16)
        rs=np.random.uniform(1.5,9,16)
        x=[blur(data[i],r) for i,r in zip(idx,rs)]; y=[data[i] for i in idx]
        # random flips
        if random.random()<.5: x=[a[:,::-1].copy() for a in x]; y=[a[:,::-1].copy() for a in y]
        xb,yb=T(x),T(y)
        l=lossf(net(xb),yb); opt.zero_grad(); l.backward(); opt.step()
        if step%100==0:
            with torch.no_grad():
                vi=list(range(0,len(va),3)); vx=T([blur(va[i],6) for i in vi]); vy=T([va[i] for i in vi])
                vl=lossf(net(vx),vy).item()
            log.append((step,l.item(),vl,time.time()-t0)); print(log[-1],flush=True)
    torch.save(net.state_dict(),os.path.join(HERE,'weights','deblur_ae.pt')); json.dump(log,open(os.path.join(HERE,'results','deblur_train_log.json'),'w'))
