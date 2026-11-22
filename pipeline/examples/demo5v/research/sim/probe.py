import re,subprocess,sys
import numpy as np
NODES="out drive o1 o2 fb g isense".split()
def sim(f, params={}):
    t=open(f).read()
    for k,v in params.items():
        t,n=re.subn(r"(\b%s=)[^\s]+"%k, r"\g<1>%s"%v, t, count=1); assert n,k
    t=re.sub(r"^meas.*\n","",t,flags=re.M)
    t=t.replace("\nrun\n","\nrun\nset wr_singlescale\nwrdata out.txt %s i(Vrail)\n"%" ".join("v(%s)"%n for n in NODES))
    open('run.cir','w').write(t)
    o=subprocess.run(['ngspice','-b','run.cir'],capture_output=True,text=True)
    if 'rror' in o.stdout+o.stderr: print((o.stdout+o.stderr)[-600:])
    d=np.loadtxt('out.txt'); return d
def show(d, times):
    for tt in times:
        i=np.searchsorted(d[:,0],tt)
        print("%7.2fms "%(tt*1e3)+" ".join("%s=%.3f"%(n,d[i,k+1]) for k,n in enumerate(NODES))+" I=%.3f"%(-d[i,-1]))
def win(d,a,b):
    m=(d[:,0]>=a)&(d[:,0]<=b); return d[m]
if __name__=="__main__":
    p=dict(a.split("=") for a in sys.argv[2:])
    d=sim(sys.argv[1],p)
    show(d,[x*1e-3 for x in (0.5,1.5,2.5,4,6,8,12,19,20.02,20.1,20.3,21,25,29.9,30.02,30.1,30.5,31,40,45.01,45.05,45.2,45.5,46,50,55.02,55.1,55.5,56,60,69)])
    o=d[:,1]; I=-d[:,-1]
    print("vmax %.3f  Imax %.2f"%(o.max(),I.max()))
