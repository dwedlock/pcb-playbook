# Layout review, stage R: cs_probe.kicad_pcb

What a supervisor would ask about on a board the electrical gates pass (playbook docs/02 section 81). Places are KiCad coordinates in mm. Ground and the scripted RF, crystal, switch-node and impedance lines are left out of the track counts.

## KiCad's own warnings (the DRC gate fails on errors only)

- via_dangling: 33
- silk_overlap: 17
- connection_width: 15
- silk_edge_clearance: 11
- silk_over_copper: 2

## Counts

| Check | Count | Stops the gate | First places |
|---|---|---|---|
| V1 vias joined on one layer only | 33 | listed | via_dangling (198.13, 39.48); via_dangling (44.48, 54.35); via_dangling (133.32, 47.77); via_dangling (69.92, 55.73) |
| P1 another net's pad standing in a supply pour | 4 | listed | AVDD (66.225, 54.727) L1; AVDD (57.812, 54.686) L1; 3V3 (102.695, 69.756) L1; VSYS (159.721, 101.148) L1 |
| P2 supply pours on an outer layer necked under 1.0 mm | 8 |  | BN_BAT_VD2 (156.92, 93.05) L1; BENCH_VIN (141.6, 79.45) L1; PT_VEF (185.16, 64.69) L1; BN_SW1 (132.68, 75.78) L1 |
| T8 runs 1.5 times the shortest path or more | 23 |  | QW_3V3 (189.683, 92.459) L1; QW_3V3 (191.213, 97.69) L1; PT_VEF (183.661, 54.538) L1; 3V3 (97.063, 50.453) L1 |
| T1 zero-length tracks | 29 | listed | QW_SDA (180.69, 28.354) L1; QW_SCL (180.69, 30.254) L1; BN_CV_O (167.252, 66.97) L1; BN_RNG_ON (181.256, 47.676) L1 |
| T2 tracks shorter than their own width | 1003 |  | QW_3V3 (179.161, 37.2) L1; QW_3V3 (185.178, 32.096) L1; QW_3V3 (180.268, 35.032) L1; QW_3V3 (107.215, 73.944) L1 |
| T3 jogs up to 0.3 mm | 265 |  | QW_SDA (184.578, 30.804) L1; QW_SDA (185.278, 30.596) L1; QW_SCL (182.484, 100.308) L1; QW_SCL (189.213, 100.7) L1 |
| T5 tracks lying along another track of their net | 103 | listed | PT_VOUT (193.392, 71.3) L1; PT_VOUT (191.052, 73.987) L1; PT_VOUT (190.852, 73.837) L1; PT_VOUT (190.852, 73.837) L1 |
| T4 joins under 80 degrees | 154 |  | QW_3V3 (181.978, 34.3) L1; QW_3V3 (180.346, 34.3) L1; QW_3V3 (179.411, 36.0) L1; QW_3V3 (191.562, 95.368) L1 |
| T6 square corners | 101 |  | QW_3V3 (180.268, 35.132) L1; QW_3V3 (191.612, 95.318) L1; QW_SDA (184.578, 30.804) L1; QW_SDA (188.213, 99.575) L1 |
| T7 tracks that stop short of their pad's centre | 125 |  | PT_VOUT (195.805, 71.9) L1; PT_VOUT (195.805, 67.0) L1; PT_VOUT (195.805, 67.0) L1; PT_VOUT (195.805, 71.9) L1 |
| V2 signal vias of one net within 1.0 mm | 4 |  | PD_CC1 (130.989, 61.98); PD_VCONN (127.914, 58.817); VBIAS_OA (49.271, 55.975); SCOPE_BUF (55.671, 56.225) |
| S1 silkscreen over a pad, other silk or the edge | 30 |  | silk_overlap (77.77, 61.56); silk_overlap (102.26, 31.3); silk_overlap (102.26, 31.3); silk_overlap (162.51, 27.64) |

Mode: board.py LAYOUT_REVIEW = "report". Over their limit: dead_via 33, zero_length 29, overlap 103, pad_in_pour 4.

## V1 vias joined on one layer only (33)

- (198.13, 39.48): Via [/WD_KICK] on L1_Top_Signal_Parts - L8_Bottom_Signal
- (44.48, 54.35): Via [/MADC_AIN3] on L1_Top_Signal_Parts - L8_Bottom_Signal
- (133.32, 47.77): Via [/LA15_B] on L1_Top_Signal_Parts - L8_Bottom_Signal
- (69.92, 55.73): Via [/SADC_IN] on L1_Top_Signal_Parts - L8_Bottom_Signal
- (45.38, 46.0): Via [/MADC_AIN1] on L1_Top_Signal_Parts - L8_Bottom_Signal
- (132.7, 60.31): Via [/PD_VBIAS] on L1_Top_Signal_Parts - L8_Bottom_Signal
- (127.41, 59.42): Via [/PD_CC2] on L1_Top_Signal_Parts - L8_Bottom_Signal
- (136.75, 60.71): Via [/PD_CC1] on L1_Top_Signal_Parts - L8_Bottom_Signal
- (130.99, 61.98): Via [/PD_CC1] on L1_Top_Signal_Parts - L8_Bottom_Signal
- (130.98, 61.22): Via [/PD_CC1] on L1_Top_Signal_Parts - L8_Bottom_Signal
- (169.38, 53.42): Via [/BN_BYP_G] on L1_Top_Signal_Parts - L8_Bottom_Signal
- (132.03, 47.77): Via [/LA13_B] on L1_Top_Signal_Parts - L8_Bottom_Signal
- (103.38, 47.99): Via [/IO3_B] on L1_Top_Signal_Parts - L8_Bottom_Signal
- (49.27, 56.88): Via [/VBIAS_SET] on L1_Top_Signal_Parts - L8_Bottom_Signal
- (127.91, 58.82): Via [/PD_VCONN] on L1_Top_Signal_Parts - L8_Bottom_Signal
- (128.41, 59.42): Via [/PD_VCONN] on L1_Top_Signal_Parts - L8_Bottom_Signal
- (145.32, 48.07): Via [/I2C_SDA] on L1_Top_Signal_Parts - L8_Bottom_Signal
- (172.49, 63.18): Via [/BN_ISET] on L1_Top_Signal_Parts - L8_Bottom_Signal
- (31.52, 94.74): Via [CC_VDD] on L1_Top_Signal_Parts - L8_Bottom_Signal
- (103.75, 67.66): Via [/RP_USB_DP] on L1_Top_Signal_Parts - L8_Bottom_Signal
- (126.98, 89.43): Via [/PWR_INT] on L1_Top_Signal_Parts - L8_Bottom_Signal
- (175.26, 79.52): Via [/BN_ISCP] on L1_Top_Signal_Parts - L8_Bottom_Signal
- (86.54, 33.22): Via [/RFDET_VSET] on L1_Top_Signal_Parts - L8_Bottom_Signal
- (89.59, 33.72): Via [/RFDET_VOUT] on L1_Top_Signal_Parts - L8_Bottom_Signal
- (89.59, 32.22): Via [RFDET_VCC] on L1_Top_Signal_Parts - L8_Bottom_Signal
- (188.1, 59.72): Via [/PTI_DP] on L1_Top_Signal_Parts - L8_Bottom_Signal
- (158.9, 44.45): Via [/BN_SNSN] on L1_Top_Signal_Parts - L8_Bottom_Signal
- (184.43, 37.71): Via [/QWA_SDA] on L1_Top_Signal_Parts - L8_Bottom_Signal
- (187.62, 31.23): Via [/QWA_SDA] on L1_Top_Signal_Parts - L8_Bottom_Signal
- (143.82, 41.22): Via [/VT_SNSP] on L1_Top_Signal_Parts - L8_Bottom_Signal
- (180.02, 67.12): Via [/PT_ISCP] on L1_Top_Signal_Parts - L8_Bottom_Signal
- (132.68, 48.38): Via [/LA14_B] on L1_Top_Signal_Parts - L8_Bottom_Signal
- (102.22, 70.17): Via [/RP_VREG_AVDD] on L1_Top_Signal_Parts - L8_Bottom_Signa

## P1 another net's pad standing in a supply pour (4)

- (66.225, 54.727) L1_Top_Signal_Parts AVDD: U38.1 (3V3) in the AVDD pour
- (57.812, 54.686) L1_Top_Signal_Parts AVDD: TP21.1 (VBIAS) in the AVDD pour
- (102.695, 69.756) L1_Top_Signal_Parts 3V3: R30.2 (RP_VREG_AVDD) in the 3V3 pour
- (159.721, 101.148) L1_Top_Signal_Parts VSYS: D8.1 (BN_BAT_VD1) in the VSYS pour

## P2 supply pours on an outer layer necked under 1.0 mm (8)

- (156.92, 93.05) L1_Top_Signal_Parts BN_BAT_VD2: 1 piece(s) of fill become 2 with 1.0 mm taken off
- (141.6, 79.45) L1_Top_Signal_Parts BENCH_VIN: 1 piece(s) of fill become 2 with 1.0 mm taken off
- (185.16, 64.69) L1_Top_Signal_Parts PT_VEF: 1 piece(s) of fill become 2 with 1.0 mm taken off
- (132.68, 75.78) L1_Top_Signal_Parts BN_SW1: 1 piece(s) of fill become 2 with 1.0 mm taken off
- (175.89, 60.65) L1_Top_Signal_Parts PT_VEF: 1 piece(s) of fill become 2 with 1.0 mm taken off
- (157.16, 98.33) L1_Top_Signal_Parts BN_BAT_VD1: 1 piece(s) of fill become 2 with 1.0 mm taken off
- (188.85, 69.75) L1_Top_Signal_Parts PT_VD2: 1 piece(s) of fill become 2 with 1.0 mm taken off
- (190.03, 84.3) L1_Top_Signal_Parts PT_VIN: 1 piece(s) of fill become 2 with 1.0 mm taken off

## T8 runs 1.5 times the shortest path or more (23)

- (189.683, 92.459) L1_Top_Signal_Parts QW_3V3: 5.0 mm to (189.482, 94.859), 2.5 mm straight
- (191.213, 97.69) L1_Top_Signal_Parts QW_3V3: 6.7 mm to (191.562, 95.368), 2.5 mm straight
- (183.661, 54.538) L1_Top_Signal_Parts PT_VEF: 7.9 mm to (186.253, 58.65), 5.2 mm straight
- (97.063, 50.453) L1_Top_Signal_Parts 3V3: 11.5 mm to (92.301, 50.453), 4.8 mm straight
- (182.381, 74.895) L1_Top_Signal_Parts PT_EN_F: 7.0 mm to (182.521, 71.71), 3.2 mm straight
- (154.939, 67.244) L1_Top_Signal_Parts BN_PG: 7.7 mm to (152.918, 70.144), 3.7 mm straight
- (195.805, 82.749) L1_Top_Signal_Parts PT_CC2: 9.0 mm to (194.792, 77.399), 5.8 mm straight
- (134.647, 63.449) L1_Top_Signal_Parts PD_TAP_EN: 4.6 mm to (135.529, 62.337), 1.5 mm straight
- (136.826, 60.712) L1_Top_Signal_Parts PD_CC1: 10.2 mm to (130.926, 61.187), 6.1 mm straight
- (160.172, 67.611) L1_Top_Signal_Parts BN_FB: 6.7 mm to (159.78, 70.83), 3.4 mm straight
- (64.074, 93.626) L1_Top_Signal_Parts S3_EN: 6.1 mm to (62.303, 95.97), 3.1 mm straight
- (32.096, 90.335) L1_Top_Signal_Parts CC_VDD: 4.5 mm to (30.306, 91.821), 2.4 mm straight
- (33.171, 92.09) L1_Top_Signal_Parts CC_VDD: 5.4 mm to (32.096, 90.335), 2.2 mm straight
- (30.306, 91.821) L1_Top_Signal_Parts CC_VDD: 4.5 mm to (28.846, 93.1), 2.0 mm straight
- (104.155, 85.319) L1_Top_Signal_Parts CHG_BATSNS: 5.2 mm to (106.2, 83.02), 3.1 mm straight
- (173.201, 77.818) L1_Top_Signal_Parts BN_FLT_N: 9.3 mm to (176.665, 75.54), 4.4 mm straight
- (160.868, 72.13) L1_Top_Signal_Parts BN_COMP: 7.5 mm to (161.599, 74.058), 2.2 mm straight
- (154.055, 70.83) L1_Top_Signal_Parts BN_SW2: 8.5 mm to (149.269, 70.298), 5.0 mm straight
- (156.435, 42.632) L1_Top_Signal_Parts BN_SNSN: 8.3 mm to (158.9, 44.45), 3.2 mm straight
- (41.993, 97.821) L1_Top_Signal_Parts S3_TXD0: 10.1 mm to (44.803, 94.7), 4.3 mm straight
- (135.9, 101.278) L1_Top_Signal_Parts PG_3V3: 18.3 mm to (143.88, 103.39), 8.9 mm straight
- (167.907, 94.034) L1_Top_Signal_Parts BN_BAT_F: 9.6 mm to (166.678, 98.005), 4.5 mm straight
- (141.135, 36.699) L8_Bottom_Signal VIO: 16.6 mm to (144.525, 44.149), 8.9 mm straight

## T1 zero-length tracks (29)

- (180.69, 28.354) L1_Top_Signal_Parts QW_SDA
- (180.69, 30.254) L1_Top_Signal_Parts QW_SCL
- (167.252, 66.97) L1_Top_Signal_Parts BN_CV_O
- (181.256, 47.676) L1_Top_Signal_Parts BN_RNG_ON
- (147.612, 34.185) L1_Top_Signal_Parts VIO_CLREF
- (110.21, 72.882) L1_Top_Signal_Parts EXP_RST_N
- (106.368, 86.531) L1_Top_Signal_Parts I2C_SCL
- (119.638, 89.98) L1_Top_Signal_Parts I2C_SCL
- (115.936, 72.882) L1_Top_Signal_Parts I2C_SCL
- (115.936, 72.232) L1_Top_Signal_Parts I2C_SDA
- (106.368, 86.031) L1_Top_Signal_Parts I2C_SDA
- (106.368, 88.031) L1_Top_Signal_Parts CHG_PSEL
- (106.368, 87.031) L1_Top_Signal_Parts CHG_STAT_N
- (167.252, 68.27) L1_Top_Signal_Parts BN_CV_P
- (110.21, 74.832) L1_Top_Signal_Parts RFDET_EN
- (191.958, 91.509) L1_Top_Signal_Parts LEP_MISO
- (110.21, 73.532) L1_Top_Signal_Parts USB_SEL
- (110.21, 74.182) L1_Top_Signal_Parts PU_EN
- (110.21, 75.482) L1_Top_Signal_Parts VT_EN_REQ
- (115.936, 76.132) L1_Top_Signal_Parts LCD_RST_N
- (115.936, 75.482) L1_Top_Signal_Parts BN_EN_REQ
- (115.936, 74.832) L1_Top_Signal_Parts BN_BAT_REQ
- (115.936, 74.182) L1_Top_Signal_Parts QW_EN
- (167.252, 67.62) L1_Top_Signal_Parts BN_CV_N
- (126.901, 61.292) L1_Top_Signal_Parts PD_VBUS
- (183.208, 70.023) L1_Top_Signal_Parts PT_ITIMER
- (183.208, 69.023) L1_Top_Signal_Parts PT_ILM
- (179.852, 77.015) L1_Top_Signal_Parts BN_EN_F
- (45.156, 64.166) L4_Signal_V LINK_MOSI

## T2 tracks shorter than their own width (1003)

- (179.161, 37.2) L1_Top_Signal_Parts QW_3V3: 0.00 mm long, 0.30 wide
- (185.178, 32.096) L1_Top_Signal_Parts QW_3V3: 0.10 mm long, 0.30 wide
- (180.268, 35.032) L1_Top_Signal_Parts QW_3V3: 0.10 mm long, 0.30 wide
- (107.215, 73.944) L1_Top_Signal_Parts QW_3V3: 0.11 mm long, 0.20 wide
- (199.512, 95.218) L1_Top_Signal_Parts QW_3V3: 0.17 mm long, 0.30 wide
- (186.282, 30.596) L1_Top_Signal_Parts QW_3V3: 0.00 mm long, 0.30 wide
- (179.161, 36.25) L1_Top_Signal_Parts QW_3V3: 0.00 mm long, 0.30 wide
- (107.467, 73.359) L1_Top_Signal_Parts QW_3V3: 0.25 mm long, 0.25 wide
- (179.411, 35.35) L1_Top_Signal_Parts QW_3V3: 0.24 mm long, 0.25 wide
- (186.278, 30.596) L1_Top_Signal_Parts QW_3V3: 0.14 mm long, 0.30 wide
- (191.213, 97.69) L1_Top_Signal_Parts QW_3V3: 0.02 mm long, 0.30 wide
- (185.178, 32.196) L1_Top_Signal_Parts QW_3V3: 0.23 mm long, 0.30 wide
- (190.109, 95.207) L1_Top_Signal_Parts QW_3V3: 0.15 mm long, 0.30 wide
- (186.924, 101.618) L1_Top_Signal_Parts QW_3V3: 0.15 mm long, 0.25 wide
- (191.313, 95.268) L1_Top_Signal_Parts QW_3V3: 0.27 mm long, 0.30 wide
- (181.936, 31.885) L1_Top_Signal_Parts QW_3V3: 0.25 mm long, 0.25 wide
- (181.882, 26.946) L1_Top_Signal_Parts QW_3V3: 0.22 mm long, 0.25 wide
- (187.313, 98.794) L1_Top_Signal_Parts QW_3V3: 0.19 mm long, 0.30 wide
- (191.612, 95.318) L1_Top_Signal_Parts QW_3V3: 0.07 mm long, 0.25 wide
- (182.966, 29.304) L1_Top_Signal_Parts QW_3V3: 0.00 mm long, 0.30 wide
- (189.682, 92.459) L1_Top_Signal_Parts QW_3V3: 0.00 mm long, 0.30 wide
- (185.262, 30.596) L1_Top_Signal_Parts QW_SDA: 0.02 mm long, 0.15 wide
- (184.528, 30.796) L1_Top_Signal_Parts QW_SDA: 0.13 mm long, 0.15 wide
- (180.662, 28.326) L1_Top_Signal_Parts QW_SDA: 0.04 mm long, 0.15 wide
- (184.028, 28.454) L1_Top_Signal_Parts QW_SDA: 0.11 mm long, 0.15 wide
- (184.478, 30.704) L1_Top_Signal_Parts QW_SDA: 0.14 mm long, 0.15 wide
- (184.478, 30.704) L1_Top_Signal_Parts QW_SDA: 0.05 mm long, 0.15 wide
- (184.428, 30.704) L1_Top_Signal_Parts QW_SDA: 0.05 mm long, 0.15 wide
- (184.274, 100.33) L1_Top_Signal_Parts QW_SDA: 0.00 mm long, 0.15 wide
- (182.966, 28.354) L1_Top_Signal_Parts QW_SDA: 0.00 mm long, 0.13 wide
- (184.428, 30.713) L1_Top_Signal_Parts QW_SDA: 0.01 mm long, 0.15 wide
- (184.274, 97.043) L1_Top_Signal_Parts QW_SDA: 0.01 mm long, 0.13 wide
- (182.965, 30.254) L1_Top_Signal_Parts QW_SCL: 0.09 mm long, 0.15 wide
- (183.828, 31.204) L1_Top_Signal_Parts QW_SCL: 0.12 mm long, 0.15 wide
- (183.735, 31.25) L1_Top_Signal_Parts QW_SCL: 0.08 mm long, 0.15 wide
- (179.612, 30.175) L1_Top_Signal_Parts QW_SCL: 0.10 mm long, 0.15 wide
- (183.778, 31.313) L1_Top_Signal_Parts QW_SCL: 0.01 mm long, 0.15 wide
- (183.785, 31.3) L1_Top_Signal_Parts QW_SCL: 0.07 mm long, 0.15 wide
- (182.966, 30.254) L1_Top_Signal_Parts QW_SCL: 0.00 mm long, 0.13 wide
- (181.785, 33.3) L1_Top_Signal_Parts QW_SCL: 0.13 mm long, 0.15 wide
- and 963 more (LAYOUT_REVIEW_R.json has all of them)

## T3 jogs up to 0.3 mm (265)

- (184.578, 30.804) L1_Top_Signal_Parts QW_SDA: 0.21 mm
- (185.278, 30.596) L1_Top_Signal_Parts QW_SDA: 0.28 mm
- (182.484, 100.308) L1_Top_Signal_Parts QW_SCL: 0.16 mm
- (189.213, 100.7) L1_Top_Signal_Parts QW_SCL: 0.29 mm
- (198.85, 38.55) L1_Top_Signal_Parts WD_KICK: 0.29 mm
- (198.85, 38.784) L1_Top_Signal_Parts WD_KICK: 0.23 mm
- (172.966, 69.874) L1_Top_Signal_Parts BN_INJ: 0.25 mm
- (156.387, 63.292) L1_Top_Signal_Parts BN_INJ: 0.20 mm
- (126.898, 46.622) L1_Top_Signal_Parts LA12_B: 0.27 mm
- (24.615, 62.389) L1_Top_Signal_Parts 3V3_S3: 0.28 mm
- (138.7, 102.36) L1_Top_Signal_Parts 3V3: 0.30 mm
- (190.547, 34.975) L1_Top_Signal_Parts 3V3: 0.25 mm
- (125.983, 88.401) L1_Top_Signal_Parts 3V3: 0.25 mm
- (125.733, 88.401) L1_Top_Signal_Parts 3V3: 0.25 mm
- (127.264, 62.404) L1_Top_Signal_Parts 3V3: 0.30 mm
- (146.165, 43.349) L1_Top_Signal_Parts 3V3: 0.28 mm
- (145.965, 42.449) L1_Top_Signal_Parts 3V3: 0.24 mm
- (74.24, 73.25) L1_Top_Signal_Parts 3V3: 0.30 mm
- (138.75, 102.31) L1_Top_Signal_Parts 3V3: 0.25 mm
- (148.532, 100.176) L1_Top_Signal_Parts 3V3: 0.28 mm
- (125.733, 88.401) L1_Top_Signal_Parts 3V3: 0.25 mm
- (99.795, 71.316) L1_Top_Signal_Parts 3V3: 0.22 mm
- (145.825, 40.494) L1_Top_Signal_Parts 3V3: 0.30 mm
- (66.075, 54.477) L1_Top_Signal_Parts 3V3: 0.25 mm
- (89.545, 63.766) L1_Top_Signal_Parts 3V3: 0.26 mm
- (148.532, 100.326) L1_Top_Signal_Parts 3V3: 0.28 mm
- (126.901, 62.142) L1_Top_Signal_Parts 3V3: 0.27 mm
- (138.78, 102.31) L1_Top_Signal_Parts 3V3: 0.26 mm
- (51.279, 53.713) L1_Top_Signal_Parts VBIAS: 0.16 mm
- (174.433, 83.515) L1_Top_Signal_Parts BENCH_VIN: 0.28 mm
- (152.346, 74.211) L1_Top_Signal_Parts BENCH_VIN: 0.25 mm
- (164.608, 93.54) L1_Top_Signal_Parts BENCH_VIN: 0.28 mm
- (139.944, 80.214) L1_Top_Signal_Parts BENCH_VIN: 0.25 mm
- (175.183, 78.015) L1_Top_Signal_Parts BENCH_VIN: 0.28 mm
- (114.231, 93.994) L1_Top_Signal_Parts VBUS_OWN_IN: 0.29 mm
- (114.232, 94.005) L1_Top_Signal_Parts VBUS_OWN_IN: 0.30 mm
- (113.431, 93.994) L1_Top_Signal_Parts VBUS_OWN_IN: 0.29 mm
- (113.431, 93.994) L1_Top_Signal_Parts VBUS_OWN_IN: 0.29 mm
- (114.231, 93.994) L1_Top_Signal_Parts VBUS_OWN_IN: 0.29 mm
- (113.081, 91.944) L1_Top_Signal_Parts OWN_OVP_G: 0.30 mm
- and 225 more (LAYOUT_REVIEW_R.json has all of them)

## T5 tracks lying along another track of their net (103)

- (193.392, 71.3) L1_Top_Signal_Parts PT_VOUT: 0.36 mm laid twice
- (191.052, 73.987) L1_Top_Signal_Parts PT_VOUT: 0.25 mm laid twice
- (190.852, 73.837) L1_Top_Signal_Parts PT_VOUT: 0.25 mm laid twice
- (190.852, 73.837) L1_Top_Signal_Parts PT_VOUT: 0.25 mm laid twice
- (190.852, 73.837) L1_Top_Signal_Parts PT_VOUT: 0.25 mm laid twice
- (138.7, 102.06) L1_Top_Signal_Parts 3V3: 0.23 mm laid twice
- (138.7, 102.06) L1_Top_Signal_Parts 3V3: 0.25 mm laid twice
- (138.7, 102.06) L1_Top_Signal_Parts 3V3: 0.23 mm laid twice
- (125.733, 88.401) L1_Top_Signal_Parts 3V3: 0.25 mm laid twice
- (115.812, 50.453) L1_Top_Signal_Parts 3V3: 0.20 mm laid twice
- (125.483, 88.401) L1_Top_Signal_Parts 3V3: 0.25 mm laid twice
- (115.612, 50.453) L1_Top_Signal_Parts 3V3: 0.20 mm laid twice
- (114.231, 93.994) L1_Top_Signal_Parts VBUS_OWN_IN: 0.29 mm laid twice
- (114.231, 93.994) L1_Top_Signal_Parts VBUS_OWN_IN: 0.10 mm laid twice
- (114.156, 93.719) L1_Top_Signal_Parts VBUS_OWN_IN: 0.29 mm laid twice
- (114.156, 93.719) L1_Top_Signal_Parts VBUS_OWN_IN: 0.29 mm laid twice
- (114.156, 93.719) L1_Top_Signal_Parts VBUS_OWN_IN: 0.29 mm laid twice
- (113.231, 93.994) L1_Top_Signal_Parts VBUS_OWN_IN: 0.30 mm laid twice
- (113.356, 93.719) L1_Top_Signal_Parts VBUS_OWN_IN: 0.30 mm laid twice
- (113.356, 93.719) L1_Top_Signal_Parts VBUS_OWN_IN: 0.29 mm laid twice
- (113.431, 93.994) L1_Top_Signal_Parts VBUS_OWN_IN: 0.29 mm laid twice
- (113.431, 93.994) L1_Top_Signal_Parts VBUS_OWN_IN: 0.60 mm laid twice
- (113.431, 94.594) L1_Top_Signal_Parts VBUS_OWN_IN: 0.60 mm laid twice
- (185.6, 87.1) L1_Top_Signal_Parts PT_VIN: 0.17 mm laid twice
- (185.6, 87.1) L1_Top_Signal_Parts PT_VIN: 0.19 mm laid twice
- (185.6, 87.1) L1_Top_Signal_Parts PT_VIN: 0.17 mm laid twice
- (52.869, 79.551) L1_Top_Signal_Parts SPI_MISO: 0.11 mm laid twice
- (127.525, 49.337) L1_Top_Signal_Parts VIO: 0.07 mm laid twice
- (45.78, 53.754) L1_Top_Signal_Parts MADC_AIN2: 0.08 mm laid twice
- (45.78, 53.829) L1_Top_Signal_Parts MADC_AIN2: 0.08 mm laid twice
- (133.291, 47.671) L1_Top_Signal_Parts LA15_B: 0.11 mm laid twice
- (133.325, 47.775) L1_Top_Signal_Parts LA15_B: 0.11 mm laid twice
- (153.043, 70.18) L1_Top_Signal_Parts BN_PG: 0.08 mm laid twice
- (152.968, 70.18) L1_Top_Signal_Parts BN_PG: 0.08 mm laid twice
- (69.98, 55.777) L1_Top_Signal_Parts SADC_IN: 0.07 mm laid twice
- (132.603, 60.212) L1_Top_Signal_Parts PD_VBIAS: 0.14 mm laid twice
- (127.414, 59.417) L1_Top_Signal_Parts PD_CC2: 0.08 mm laid twice
- (127.414, 59.417) L1_Top_Signal_Parts PD_CC2: 0.08 mm laid twice
- (127.414, 59.417) L1_Top_Signal_Parts PD_CC2: 0.08 mm laid twice
- (127.414, 59.342) L1_Top_Signal_Parts PD_CC2: 0.08 mm laid twice
- and 63 more (LAYOUT_REVIEW_R.json has all of them)

## T4 joins under 80 degrees (154)

- (181.978, 34.3) L1_Top_Signal_Parts QW_3V3: 45 degrees
- (180.346, 34.3) L1_Top_Signal_Parts QW_3V3: 45 degrees
- (179.411, 36.0) L1_Top_Signal_Parts QW_3V3: 45 degrees
- (191.562, 95.368) L1_Top_Signal_Parts QW_3V3: 22 degrees
- (107.715, 73.332) L1_Top_Signal_Parts QW_3V3: 39 degrees
- (179.515, 35.132) L1_Top_Signal_Parts QW_3V3: 45 degrees
- (184.428, 30.713) L1_Top_Signal_Parts QW_SDA: 50 degrees
- (184.428, 30.713) L1_Top_Signal_Parts QW_SDA: 50 degrees
- (184.478, 30.704) L1_Top_Signal_Parts QW_SDA: 10 degrees
- (183.778, 31.313) L1_Top_Signal_Parts QW_SCL: 59 degrees
- (183.735, 31.25) L1_Top_Signal_Parts QW_SCL: 11 degrees
- (193.605, 71.6) L1_Top_Signal_Parts PT_VOUT: 10 degrees
- (193.605, 71.6) L1_Top_Signal_Parts PT_VOUT: 29 degrees
- (193.605, 71.6) L1_Top_Signal_Parts PT_VOUT: 18 degrees
- (193.892, 71.8) L1_Top_Signal_Parts PT_VOUT: 10 degrees
- (193.705, 71.8) L1_Top_Signal_Parts PT_VOUT: 18 degrees
- (40.294, 90.07) L1_Top_Signal_Parts 3V3_S3: 79 degrees
- (138.7, 102.06) L1_Top_Signal_Parts 3V3: 11 degrees
- (138.7, 102.06) L1_Top_Signal_Parts 3V3: 21 degrees
- (138.7, 102.06) L1_Top_Signal_Parts 3V3: 18 degrees
- (190.297, 34.925) L1_Top_Signal_Parts 3V3: 11 degrees
- (115.812, 50.453) L1_Top_Signal_Parts 3V3: 45 degrees
- (115.812, 50.453) L1_Top_Signal_Parts 3V3: 45 degrees
- (126.964, 62.404) L1_Top_Signal_Parts 3V3: 27 degrees
- (148.802, 100.261) L1_Top_Signal_Parts 3V3: 73 degrees
- (148.802, 100.261) L1_Top_Signal_Parts 3V3: 31 degrees
- (164.95, 30.899) L1_Top_Signal_Parts 3V3: 42 degrees
- (101.8, 67.3) L1_Top_Signal_Parts 3V3: 67 degrees
- (153.444, 43.605) L1_Top_Signal_Parts 3V3: 27 degrees
- (90.34, 52.75) L1_Top_Signal_Parts 3V3: 45 degrees
- (164.95, 27.499) L1_Top_Signal_Parts 3V3: 42 degrees
- (164.95, 24.099) L1_Top_Signal_Parts 3V3: 42 degrees
- (199.2, 40.75) L1_Top_Signal_Parts 3V3: 26 degrees
- (66.025, 54.227) L1_Top_Signal_Parts 3V3: 11 degrees
- (58.166, 56.57) L1_Top_Signal_Parts VBIAS: 57 degrees
- (44.48, 54.354) L1_Top_Signal_Parts MADC_AIN3: 45 degrees
- (160.868, 76.03) L1_Top_Signal_Parts BENCH_VIN: 45 degrees
- (174.584, 84.853) L1_Top_Signal_Parts BENCH_VIN: 45 degrees
- (112.066, 82.907) L1_Top_Signal_Parts VBUS_OWN_IN: 50 degrees
- (113.356, 93.719) L1_Top_Signal_Parts VBUS_OWN_IN: 40 degrees
- and 114 more (LAYOUT_REVIEW_R.json has all of them)

## T6 square corners (101)

- (180.268, 35.132) L1_Top_Signal_Parts QW_3V3
- (191.612, 95.318) L1_Top_Signal_Parts QW_3V3
- (184.578, 30.804) L1_Top_Signal_Parts QW_SDA
- (188.213, 99.575) L1_Top_Signal_Parts QW_SDA
- (181.521, 66.754) L1_Top_Signal_Parts PT_VEF
- (183.663, 53.95) L1_Top_Signal_Parts PT_VEF
- (186.253, 53.95) L1_Top_Signal_Parts PT_VEF
- (24.615, 69.914) L1_Top_Signal_Parts 3V3_S3
- (51.279, 53.713) L1_Top_Signal_Parts VBIAS
- (160.868, 76.68) L1_Top_Signal_Parts BENCH_VIN
- (175.183, 78.015) L1_Top_Signal_Parts BENCH_VIN
- (114.381, 91.944) L1_Top_Signal_Parts VBUS_OWN
- (114.381, 91.019) L1_Top_Signal_Parts VBUS_OWN
- (113.081, 91.944) L1_Top_Signal_Parts OWN_OVP_G
- (110.716, 84.922) L1_Top_Signal_Parts OWN_OVP_OV
- (123.9, 72.6) L1_Top_Signal_Parts PT_VIN
- (178.39, 81.935) L1_Top_Signal_Parts BN_VD1
- (140.785, 37.999) L1_Top_Signal_Parts VIO
- (121.416, 45.021) L1_Top_Signal_Parts LA11_B
- (130.941, 41.261) L1_Top_Signal_Parts LA15_B
- (130.941, 45.021) L1_Top_Signal_Parts LA15_B
- (157.63, 28.2) L1_Top_Signal_Parts PEN_LED_J
- (99.986, 45.021) L1_Top_Signal_Parts IO2_B
- (137.859, 76.791) L1_Top_Signal_Parts BN_SW1
- (126.175, 81.246) L1_Top_Signal_Parts VBAT
- (189.683, 93.409) L1_Top_Signal_Parts LEP_SCK
- (126.179, 45.021) L1_Top_Signal_Parts LA13_B
- (107.129, 45.021) L1_Top_Signal_Parts IO5_B
- (43.848, 97.24) L1_Top_Signal_Parts RP_RUN
- (160.868, 70.18) L1_Top_Signal_Parts BN_VOUT
- (123.803, 82.901) L1_Top_Signal_Parts VBAT_P
- (104.748, 45.021) L1_Top_Signal_Parts IO4_B
- (42.482, 69.725) L1_Top_Signal_Parts S3_EN
- (150.277, 65.502) L1_Top_Signal_Parts BN_VCC
- (176.7, 93.737) L1_Top_Signal_Parts PTI_OVP_VS
- (140.385, 37.999) L1_Top_Signal_Parts VT_BB
- (63.215, 88.35) L1_Top_Signal_Parts CC_GDO0
- (103.975, 84.041) L1_Top_Signal_Parts TS
- (104.235, 90.606) L1_Top_Signal_Parts CHG_BTST
- (93.601, 48.779) L1_Top_Signal_Parts IO1_B
- and 61 more (LAYOUT_REVIEW_R.json has all of them)

## T7 tracks that stop short of their pad's centre (125)

- (195.805, 71.9) L1_Top_Signal_Parts PT_VOUT: J4.A4: 0.53 mm from its centre
- (195.805, 67.0) L1_Top_Signal_Parts PT_VOUT: J4.A9: 0.62 mm from its centre
- (195.805, 67.0) L1_Top_Signal_Parts PT_VOUT: J4.B4: 0.62 mm from its centre
- (195.805, 71.9) L1_Top_Signal_Parts PT_VOUT: J4.B9: 0.53 mm from its centre
- (192.6, 65.775) L1_Top_Signal_Parts PT_VOUT: C50.1: 0.45 mm from its centre
- (64.326, 96.546) L1_Top_Signal_Parts 3V3_S3: C20.1: 0.45 mm from its centre
- (64.107, 98.257) L1_Top_Signal_Parts 3V3_S3: C21.1: 0.31 mm from its centre
- (96.162, 73.226) L1_Top_Signal_Parts 3V3: C28.1: 0.24 mm from its centre
- (184.893, 59.46) L1_Top_Signal_Parts 3V3: C51.1: 0.28 mm from its centre
- (99.762, 73.226) L1_Top_Signal_Parts 3V3: C29.1: 0.19 mm from its centre
- (91.962, 72.726) L1_Top_Signal_Parts 3V3: C27.1: 0.31 mm from its centre
- (52.239, 76.901) L1_Top_Signal_Parts 3V3: R23.2: 0.32 mm from its centre
- (197.606, 33.776) L1_Top_Signal_Parts 3V3: C109.1: 0.28 mm from its centre
- (196.587, 61.603) L1_Top_Signal_Parts 3V3: U16.5: 0.66 mm from its centre
- (159.144, 46.635) L1_Top_Signal_Parts 3V3: C93.1: 0.28 mm from its centre
- (169.58, 45.876) L1_Top_Signal_Parts 3V3: C95.1: 0.28 mm from its centre
- (125.967, 63.206) L1_Top_Signal_Parts 3V3: C57.1: 0.31 mm from its centre
- (109.72, 70.25) L1_Top_Signal_Parts 3V3: C205.1: 0.28 mm from its centre
- (86.488, 71.67) L1_Top_Signal_Parts 3V3: C18.1: 0.28 mm from its centre
- (88.441, 87.639) L1_Top_Signal_Parts 3V3: C148.1: 0.45 mm from its centre
- (157.769, 52.025) L1_Top_Signal_Parts 3V3: U24.6: 0.97 mm from its centre
- (190.92, 33.85) L1_Top_Signal_Parts 3V3: C206.1: 0.28 mm from its centre
- (173.201, 78.838) L1_Top_Signal_Parts 3V3: R64.2: 0.32 mm from its centre
- (120.875, 50.453) L1_Top_Signal_Parts 3V3: U52.1: 0.19 mm from its centre
- (67.332, 53.509) L1_Top_Signal_Parts 3V3: C131.1: 0.28 mm from its centre
- (171.477, 66.97) L1_Top_Signal_Parts 3V3: U25.8: 0.81 mm from its centre
- (118.181, 92.975) L1_Top_Signal_Parts 3V3: U1.5: 0.66 mm from its centre
- (157.394, 46.155) L1_Top_Signal_Parts 3V3: U20.6: 0.14 mm from its centre
- (49.371, 76.979) L1_Top_Signal_Parts 3V3: R24.2: 0.32 mm from its centre
- (91.359, 59.588) L1_Top_Signal_Parts 3V3: C38.1: 0.47 mm from its centre
- (102.855, 63.508) L1_Top_Signal_Parts 3V3: C30.1: 0.21 mm from its centre
- (93.828, 59.507) L1_Top_Signal_Parts 3V3: C24.1: 0.28 mm from its centre
- (193.92, 26.8) L1_Top_Signal_Parts 3V3: C202.1: 0.28 mm from its centre
- (71.638, 71.275) L1_Top_Signal_Parts 3V3: J15.8: 0.07 mm from its centre
- (27.876, 93.1) L1_Top_Signal_Parts 3V3: FB2.1: 0.30 mm from its centre
- (183.352, 48.893) L1_Top_Signal_Parts 3V3: R92.1: 0.32 mm from its centre
- (145.381, 103.924) L1_Top_Signal_Parts 3V3: R13.1: 0.21 mm from its centre
- (199.38, 41.9) L1_Top_Signal_Parts 3V3: C203.1: 0.28 mm from its centre
- (86.927, 51.822) L1_Top_Signal_Parts 3V3: C175.1: 0.32 mm from its centre
- (175.31, 35.971) L1_Top_Signal_Parts 3V3: C104.1: 0.28 mm from its centre
- and 85 more (LAYOUT_REVIEW_R.json has all of them)

## V2 signal vias of one net within 1.0 mm (4)

- (130.989, 61.98) PD_CC1: 0.76 mm from the via at (130.976, 61.217)
- (127.914, 58.817) PD_VCONN: 0.78 mm from the via at (128.414, 59.417)
- (49.271, 55.975) VBIAS_OA: 0.90 mm from the via at (49.271, 55.075)
- (55.671, 56.225) SCOPE_BUF: 0.90 mm from the via at (55.671, 57.125)

## S1 silkscreen over a pad, other silk or the edge (30)

- (77.77, 61.56): Footprint text of BZ1 (+); Segment of R148 on F.Silkscreen
- (102.26, 31.3): PCB text 'VIO 1 2 GND' on F.Silkscreen; Segment of J16 on F.Silkscreen
- (102.26, 31.3): PCB text 'VIO 1 2 GND' on F.Silkscreen; Segment of J16 on F.Silkscreen
- (162.51, 27.64): Segment of D16 on F.Silkscreen; Segment of D17 on F.Silkscreen
- (162.51, 28.64): Segment of D16 on F.Silkscreen; Segment of D17 on F.Silkscreen
- (164.03, 27.31): Segment of D17 on F.Silkscreen; Segment of D16 on F.Silkscreen
- (164.03, 27.31): Segment of D17 on F.Silkscreen; Segment of D16 on F.Silkscreen
- (162.51, 27.64): Segment of D16 on F.Silkscreen; Segment of D17 on F.Silkscreen
- (162.51, 28.64): Segment of D16 on F.Silkscreen; Segment of D17 on F.Silkscreen
- (164.03, 27.36): Segment of D17 on F.Silkscreen; Segment of D16 on F.Silkscreen
- (162.51, 31.04): Segment of D15 on F.Silkscreen; Segment of D16 on F.Silkscreen
- (162.51, 30.76): Segment of D16 on F.Silkscreen; Segment of D15 on F.Silkscreen
- (162.51, 31.04): Segment of D15 on F.Silkscreen; Segment of D16 on F.Silkscreen
- (164.03, 30.71): Segment of D16 on F.Silkscreen; Segment of D15 on F.Silkscreen
- (162.51, 31.04): Segment of D15 on F.Silkscreen; Segment of D16 on F.Silkscreen
- (162.51, 32.04): Segment of D15 on F.Silkscreen; Segment of D16 on F.Silkscreen
- (164.03, 30.76): Segment of D16 on F.Silkscreen; Segment of D15 on F.Silkscreen
- (187.8, 53.67): Footprint text of J5 (+); Pad 1 [BENCH_OUT] of C92 on L1_Top_Signal_Parts
- (197.0, 42.58): PCB text 'BENCH 0.8-20V' on F.Silkscreen; Pad 2 [GND] of C203 on L1_Top_Signal_Parts
- (203.0, 20.0): Segment on Edge.Cuts; Segment of J11 on F.Silkscreen
- (203.0, 20.0): Segment on Edge.Cuts; Segment of J11 on F.Silkscreen
- (204.0, 105.0): Segment on Edge.Cuts; Segment of J5 on F.Silkscreen
- (204.0, 105.0): Segment on Edge.Cuts; Segment of J5 on F.Silkscreen
- (21.0, 106.0): Segment on Edge.Cuts; Segment of U7 on F.Silkscreen
- (21.0, 106.0): Segment on Edge.Cuts; Segment of U7 on F.Silkscreen
- (21.0, 106.0): Segment on Edge.Cuts; Segment of U7 on F.Silkscreen
- (203.0, 20.0): Segment on Edge.Cuts; Segment of J10 on F.Silkscreen
- (203.0, 20.0): Segment on Edge.Cuts; Segment of J10 on F.Silkscreen
- (203.0, 20.0): Segment on Edge.Cuts; Segment of J9 on F.Silkscreen
- (203.0, 20.0): Segment on Edge.Cuts; Segment of J9 on F.Silkscreen
