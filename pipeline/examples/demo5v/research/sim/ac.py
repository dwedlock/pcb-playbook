import re,subprocess,sys,numpy as np
def loop(params, mode="cv"):
    t=open('output_stage.cir').read()
    for k,v in params.items():
        t,n=re.subn(r"(\b%s=)[^\s]+"%k, r"\g<1>%s"%v, t, count=1); assert n,k
    t=t.replace("Ven en 0 PWL(0 0 1m 0 1.01m 3.3)","Ven en 0 3.3")
    t=re.sub(r"Vdac dac 0 PWL\([^)]*\)","Vdac dac 0 {vset}",t)
    t=re.sub(r"S1 l1 0 sw 0 SWM\nVsw.*\n","Rl2 l1 0 1m\n",t)
    t=re.sub(r"S2 out sh shc 0 SWM\nRsh sh 0 10m\nVshc.*\n","",t)
    if mode=="cv":
        t=t.replace("Rfa out fb 15k","Vinj out outx DC 0 AC 1\nRfa outx fb 15k"); assert "Vinj" in t
        a,b="out","outx"
    else:
        t=t.replace("Rin2 isense n2 {rin2}","Vinj isense isx DC 0 AC 1\nRin2 isx n2 {rin2}")
        a,b="isense","isx"
    t=re.sub(r"\.tran.*\n",".ac dec 40 10 2meg\n",t)
    t=re.sub(r"\.control.*?\.endc","\n.control\nset noaskquit\nrun\nset wr_singlescale\nwrdata ac.txt vr(%s) vi(%s) vr(%s) vi(%s)\nop\nprint v(out) v(isense) v(drive) v(o1) v(o2)\n.endc"%(a,a,b,b),t,flags=re.S)
    open('acrun.cir','w').write(t)
    o=subprocess.run(['ngspice','-b','acrun.cir'],capture_output=True,text=True)
    d=np.loadtxt('ac.txt'); f=d[:,0]; A=d[:,1]+1j*d[:,2]; B=d[:,3]+1j*d[:,4]
    T=-A/B
    mag=np.abs(T); ph=np.unwrap(np.angle(T))*180/np.pi
    opv=re.findall(r"v\((\w+)\) = ([-\d.e+]+)",o.stdout)
    # crossover
    idx=np.where((mag[:-1]>=1)&(mag[1:]<1))[0]
    res=[]
    for i in idx:
        res.append((f[i], 180+ph[i] if ph[i]<0 else ph[i]-180))
    # gain margin: where phase crosses -180
    return res, dict(opv), (f,mag,ph)
if __name__=="__main__":
    mode=sys.argv[1]
    for arg in sys.argv[2:]:
        p=dict(a.split("=") for a in arg.split(",")) if arg!="-" else {}
        r,opv,_=loop(p,mode)
        print("%-40s"%arg, " ".join("fc=%.0fHz PM=%.0f"%x for x in r) or "no crossover", "| out=%s is=%s"%(opv.get('out'),opv.get('isense')))
