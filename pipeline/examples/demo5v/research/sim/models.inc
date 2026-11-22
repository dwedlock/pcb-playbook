* behavioural models for the loop study (not vendor models)
.model PFET PMOS (LEVEL=1 VTO={vto} KP={kp} LAMBDA=0.02)
.model Q3904 NPN (IS=6.734f BF=300 VAF=74 IKF=66.78m ISE=6.734f NE=1.26 BR=0.74 RB=10 RC=1 CJE=4.5p CJC=3.6p TF=301p TR=240n)
.model DSCH D (IS=2u N=1.05 RS=0.6 CJO=10p)
.model D4148 D (IS=4n N=1.9 RS=0.6 CJO=2p)
.model DSS D (IS=30u N=1.1 RS=0.08 CJO=110p)
.model DCL D (IS=1n N=0.05)
* MCP6002-like: 1 MHz GBW, 0.6 V/us, rail to rail, 3.3 V supply
.subckt OPA p n out vcc
Bg 0 x I = 60u*tanh(628u*(v(p)-v(n))/60u)
Rx x 0 640meg
Cx x 0 100p
Dh x ch DCL
Vh ch 0 3.27
Dl cl x DCL
Vl cl 0 0.03
E1 y 0 x 0 1
R2 y z 1k
C2 z 0 53p
E2 o 0 z 0 1
Ro o out 300
.ends
* INA180A1-like: gain 20, 350 kHz, out 0..3.27
.subckt INA p n out
B1 a 0 V = min(max(20*(v(p)-v(n)),0.005),3.27)
R1 a b1 1k
C1 b1 0 455p
E9 out 0 b1 0 1
.ends

.model Q3906 PNP (IS=1.41f BF=180 VAF=18.7 IKF=80m ISE=0 BR=4.977 RB=10 RC=2.5 CJE=8p CJC=9.7p TF=179p TR=33n)
