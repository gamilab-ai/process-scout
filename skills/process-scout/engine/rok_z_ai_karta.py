#!/usr/bin/env python3
# Plik zbudowany przez NARZEDZIA/scripts/skill_family_sync.py ze zrodla NARZEDZIA/SKILL-FAMILY/tools/.
# Nie edytuj recznie: zmiana idzie przez zrodlo i synchronizacje, skrot pilnuje skill-family.lock.json.
"""Karta \u201eM\u00f3j rok z AI 2026\u201d: liczona i sk\u0142adana na komputerze uczestnika.

Polecenie karty roku dla skilli AI Biznes Lab - Master, AI Biznes Lab - Next Level,
AI Marketing Lab i Czujki firmy (narz\u0119dzie rodziny skilli, \u017ar\u00f3d\u0142o
`NARZEDZIA/SKILL-FAMILY/tools/`). Wej\u015bcie: lokalne statystyki z `rok_z_ai_statystyki.py`
(liczone w tym samym procesie, w skillu z kopii osadzonej w tym pliku, albo z pliku JSON), programy wykryte z zainstalowanych
skilli i gotowa scena (Gami z towarzyszami program\u00f3w uczestnika, bez tekstu).
Wyj\u015bcie: dwa pliki PNG, 4:5 (1080x1350) i 9:16 (1080x1920).

Zasady:
1. Zero wysy\u0142ki danych. Statystyki, typ i karta zostaj\u0105 na komputerze. Sie\u0107 s\u0142u\u017cy
   wy\u0142\u0105cznie do pobrania scen (publiczne pliki statyczne, ca\u0142y zestaw scen dla
   zestawu program\u00f3w naraz, bez parametr\u00f3w osoby), a ka\u017cdy plik sceny jest
   sprawdzany skr\u00f3tem sha256 z manifestu.
2. Tekst sk\u0142ada si\u0119 deterministycznie: kontury znak\u00f3w Geist (SIL Open Font License 1.1)
   z pliku glif\u00f3w, w\u0142asny rasteryzator pokrycia, w\u0142asny koder PNG. Te same dane daj\u0105
   te same piksele na macOS, Windows i Linux. Wy\u0142\u0105cznie biblioteka standardowa.
3. Na karcie nie ma dat ani zakresu okresu, tylko \u201eM\u00f3j rok z AI 2026\u201d, i nie ma nazw
   narz\u0119dzi ani dostawc\u00f3w AI (karta m\u00f3wi \u201epraca z agentami AI\u201d).
4. Typ wynika z regu\u0142 (najrzadszy pasuj\u0105cy), wygl\u0105d z typu; uczestnik mo\u017ce przed
   zapisem wybra\u0107 inny pasuj\u0105cy typ (`--typ`) albo inny wygl\u0105d (`--wyglad`).

U\u017cycie:
  python3 rok_z_ai_karta.py --podglad                       # typ, pasuj\u0105ce typy, teksty, bez obrazu
  python3 rok_z_ai_karta.py --folder . --forma k             # karta z liczenia w tym procesie
  python3 rok_z_ai_karta.py --statystyki rok.json --programy master,nextlevel --wyglad B --folder .
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import hashlib
import json
import math
import os
import re
import struct
import sys
import zlib
from pathlib import Path

CONTRACT = "rok_z_ai_karta_v1"
YEAR = 2026
HERE = Path(__file__).resolve().parent
ASSETS_DIR = HERE / "rok_z_ai_karta_zasoby"
# Zasoby osadzane przez skill_family_sync.py w pliku dla skilla (z: zlib+base85, b85: base85);
# w \u017ar\u00f3dle puste i czytane z plik\u00f3w obok. Licznik jedzie w tym samym pliku, bo AI Marketing Lab
# uruchamia narz\u0119dzie z potoku, bez folderu obok.
ASSET_NAMES = ("geist_glify.json", "rok_z_ai_statystyki.py")
EMBEDDED_ASSETS: dict[str, str] = {
"geist_glify.json": """
z:c-oY_Y14whk}mlD{)(|x0%eE*mBmq17DYrs5M`MNLBNeo6czX1etkV>=5+VH-7)j6%F3#zib^t{%qo2TkAL$H$@#SM&j0p*{U85!I)wJaUhVC0bvm!?ZM5
Iq?JN3k|L6bsxA5Q}@>Q~5|H(a~y$iXkY)xW+ZP{*B!*Dyu4#{7u@1pAsy7v7|jU<Rh-S_INT79!_;`PSH^J^$VuFxid)thUSSo^hF6K|}&MjfjWsOzn~zaj
lq@`v<)f9D6E_HRw=YzukRu+Dlb97D@P5lHPQcUBu!YYntc7e~rj=RH93Kz-5o@(r~z)2&m7-8!Bm4M5^=Z=WuSJ!xv4)i(!J#KUX!Hpg)M@@I!XMAcpL9S8
Xw+l-Pc(1Qp2dunm#>PrSqrw7-ub$@szFq<7^0^kFD(XX9ihnC*e>zaa2O&DaRjt4=e3IxdUI60m2X`d+urqxpH*^PuN+#gP5OV*#%Ab=vz#h`JcTuh8-YLM
k#oq7%KJxs2fJ!w*Emw4s5bT$QZLyNWh{i#%Au?`m0#{zpV=pb8+i6f=}CAtp1?8jYPip~ywqqTZJ{KJVBCz$KCjfOD1wT6&_Ron05DR6aqHB*d7^LgQSS9r
L57HbG%5_J)|$Z0zgax>n!%Q2wI#o1tEv^0$@n7p5(d2~0R>I`Y_Dmtb_#S$|4!x{R{qUg<^xFv3#%bHyVjYj9#ZXF?{n(C|LNarADVBWb|1ycl5QkIWwuo@
_8Us*|`90N`GKB~Lr4fGhR)J~r45vsndW!%1AzjkQefXDsc{=8;hPxDhMc+8+9+IZD(i;f2i41?uZ!?ldC+p(}Il_8_i8s+C$8;6y7V_?5^U^ec@qXC7Kpyn
2yuO00CtZR0!Om0`ib6a4>?9+iL*Z%E~XGCDa>l+MtFvBiKVH<Eg8E;G!NzUoIf(p}Sg9uFyA$&IT9-x}&-WX{!Ko7g`N{gkPLwMW0JMQ~Q&S%0fpEnGg$O<
b8jbD#aFC@&Lh8MDGDvku;WuL0<*6D0Ot16(>?8t~*RWH1R_Gqsz(bhUEv9SFZ+`7kUg~-?atJ`X!<P@8t+A`_aKBK6W2=!cgb=Ypwy`WC4=(4*uFzFAcdLB
8;{&RME#P@wKlxC2r_i>{jc)do|;7Yj-lT2X^t?VW?s3ei;!OKEc>}JWR?vtwc*p)`=N(*W;yg7&8dFU6VN^iforEA2MPDlBgb^mZqM-EeaZN{U-GAs9c-Fi
ta_WkPhNcnOoiEqD?Zl8#bOcTnPs^>mXdPaL_6p^gFQEvW+W_ZZq$H&EezZIc-@157jGZx2b{iSLWSR@aRKb*Fw@au*W;)%sY-n5Ul0AQ#Ni#fcWf-5^xcF%
H)u8t;Zy=I^#W_BoiMxD7XG|%|;K%SD-Uaj=I);wnM=?KDz+b3D<ke${Wm)!H1Bwv^PAI_HVEi2f3;!<2?TWyb>lM5&CNXPGw01{RMtTk;C;R5qNX)|B5?00
aDYjt-!*Upci+fv4h?tNxd!h8mdw+*!u4pvmGAWw8x?P?UgfUD^r&U#oa0Q;7G;yQM!Y53lcj&8%3jdW-(x+2b`-O_Ma;g%x!9%Xu`2Hv1esZyPGdb&&OYoI
~&o!M<w84#-*0t=@Z-xLe&<!N)@#qdRYRq@szj?_UK${mix%$$YvWQi_7;x@>~wUfZU+YHXy!(D$W2|eX?ZH{E_{F+cctqk2Dy-qte5V5Ng9xxShlp=-Ac{1
XQ$MZ7lGvbALV(g+YM}^=1jPHZNe(gi0h~hpC)jZDUCumdoKBzg$&Q%p>voT=!g;Hr&G`%u1W)|HyTxKF|Dfp9h+8A~oT9$a$8!f!w$>M@yQnOuL&^`IJb2_
i)`iHY>CB7@mrUx?D!H0(;i?-avcvYBd`I5vimg)C7uy`E#U^ZYHN1?);_OD6E>(i&fybc3k+&&U%G&|U07aI+SG}G&}M7J;Bm*-h9U|X{Lhr^h}+SQ8*w#E
Hs(VM>8HR?FWhTX<BSa9&FVX#BN+@4zw00DF*F04#y`06iqLVMS_Z?K7CkgdB^VAxiWol28o<-U=C+0)!C^iCt%-8-oKdv2@7rGiRlCz^%*%WI5n^_hBJRbJ
Ao)G2pIRN}Vrb=Qq8XT%C*br|Zkh!EG9R{~;Td~I)w4eYtxF|(?OURTVGg|bn&lbzE|nUu1SOXTOzURSHTd9r1m^A7ahG=!td7OH_-SW>bP3EflbaGht5K9i
FR{H}oe^VMd7bzm~u$)#G4VujH^HKrZvnHs)E<+=S*coUpM$BUh>-p}2w;x_+q;_wPw+SR^}9Tb;{hRyzXcafu61ACeIxM#I9)XeVaq4-9OjG>Ojb`2t*r`C
<7gL4vm!j*U#)-JUOsFkRu%x%NNZMf;$*u%a&i*Gjo0N@Yj=rBVTQ?HWKyWz)h<SidfQp<a+ieSeAJe)PEweI%voRmmxq+LGuQ=BUsErPWrTs6*eY=>x^OsM
i>(C+5DT5Eo<;3Y2ms4>ZiM!I_KSARIEsS>4K9_EVjBug3tRW`uB*T5vp+-^WFtR=`8toItx$>;)1LEW5tPU$}PdT+)qMlPfEpPd<dUZzV%#dv`MIr&*zfQz
LkyUNDHiIxAe*QH7cd84QLXS&TcUazyLQZuEi@rVSw1H2LIyW@15it=EzkjlHXc&y37VqXk<!l!bM)2lO2TT#ftg!~ZdDHqd=;o#esa`#uvZL}iLf@*&_X95
%NLJ@SUrOvTcbhvxNxfy4M+c=!ntD$X0LXe&=hh+_5i7k@q(qg2-NMNCt>r#nIpahEtEx4?fgNeEk$(V@3D+BHu?IT^0#MXJ5|KVKOFzLIMLt)$wS*j~tRq}
i!PORK|=(CeNX!9<%lE9HIZ5m7w)%eoAf}qs&16O9F*~pBa3xl@nHiV9(u@)se7*)<$0n=t(g(6)eMb@`J92u<PnzZeCI5yi{%#dp)wBhWsD1w+;*_PV{Ul+
u3VN}Iyz+tG()vJ9vJsk;35MIM(Q)7*}K=MdwZXDW-d--rR#vSX_9y_w#2X%Xr{vVF1fX1dY5t$x%8hLeS?oPj4fcG|8qp+He8@IuU!}Z5!fPC7@@w3}qfXr
`UQ_j8<%HY6ThhRX=x%oK5M0Zb(s9FuDd#yZs>{|D^Uz^C6;KvWRiyljav3di{>_rU@pZEQKES7@})VxFE{lNM%=<9^KGHz9ryM+m7*U>RQW@CBH6q=7BT52
4~N0Xgob^e8Lr#($qjpJTw!I0H{3(iM#{&2AER0iO~MFO1r^i_uPxpFPNCbL<$iMHt)ly^Bf*YigcYK3+Yh+=Cez5`z*%%e>(0JzX839VRWGe-FXhM?Wcxbt
aU4&or40UIRJ9rDLVJHVmE6`=hfsCRZd4GZ6Q8WZlr85@aPtoH0_VqrJGeX2n8$<`kNdhrq^_7897F~;NgA@rtv0fCFOOA@V{-F;}e{&lFg8W^8|QStfNwO)
TX3n=R)edR(h<ka`h4gQ5L{n7d}26-`grO;tre&o-Z*K4MaddQYH-WVOq82wx_r((d$WS^CS04$m)1nS|ut6r$lJ&u>%VYrvC5pDPR9}iJAaWvSs`MB<Plm&
wO?fV0S#?iX~?9A01mOy7cYATg|L&13ObTAwxS7n+#LcOfCTo>B(Lg<NdWov`I%7fqOC(^oN#&x64U?w9j{vd(=aD;jpR+}r`wV&C3G>+PD)G5EdrorWO8IU
R23VZLbqLf7KbHM}Hrdmtn@vQV9a7%9`_O&E<dD&aOwUW$L-<V$Hh+Co<@J$D&ZSmE3Am`uy6dKjgSgG}*5CM1EL$1Pk{_v`W13$=aH3%tN0=U8%Pa@b3iSa
bN(v`Y#d@D0}dvFk>N^#X@M@6!oGeh~~bHu+aepv3`&=)k3YCY8W*=trqYjbw%u<dy@sL<HKr<yyY)8+Z|wR*evzVX>k+_}0O)lYZs<9jLA8>vsElUXcYn76
G9-+=GV*2pTT)8cIjwvh$argzQyiCukG-6H(+r-C{3?e-HK0YRNE0P8{55yrK8VcnnZv?kkXfRF^d_}!Nk!%b<t2dl4%gq6phZj$9haA(O#+kj0tPsgH7v|k
JVOP}3<ah|c<@weTqe4GB_EDMoY18&cIB^4YugO_&zOTgtW4*72Ijd+qcs%`7al2*kd2p0EvYt+Llulz~2)ec`^&1#jmDsla219%;pyrWhFVo(8Q7Ldn1{Q1
Kv5C3q8sv?Zwp#wRaBK%#4?^}Rai#}I|Rtw+2F=*`%>auI=XYHL5$V8}4=M}Uyt0wtp1F`2}`NPTBcv(}PQB_&sB@2)|OuqK8e(37w7lA&Gzj$GHQDb6BaN2
G5Y9K{YfE;BHwa8HJ^tw&8!3Ax=>C7g@7G)NUQ+4GxW*HM^px3PJ%YJ)NYwLRkC|qg9ATFMEgK^IY8kgCjRQ3Dwqt^ZTpWA~u$KlBg4&rXOB;v)b@nMRexmc
QvcPAm3ZK)Etl4fCv!0{-rzs%`6E*RrirN3g<86!*<i{`uVX-@_0ek+x}P8Ag{?>YvJ)<?O-hnL4MIU!Bfn?pfw<ORTJpQ_lhP|Uf7>fD0CXW#CVt9+CWmYS
WF3~*bH$LV3?F$60TCtwZ~NLm-ykgn8bO@!M%E;4kKB>HZ?b_s}-XPa5E3ax+kTFC3Wv=sCVhF++sQS;tPw<wnubZO#2i=#|aSCcXKSbvauO%;Cz67o?_@p}
G!F}8cnzz=T4bkhq<@bk{88)_3MT}7)3l2rg|zHSmDbM}X0xVK3QASrQC8x)1NRZc*<Njv!ARLsp?a>C?PI=)YF8JkOvHQPd~DyF-SUOQdzhE4b9jH!^V)4B
;=0A9eJg{?F%GI)yZxKhJ<AL8ri7YCQ*s=&c(@z5<+3sI?q?%fIBl6F<P811cEi9{PqknBI(R{p-KIWtJIW;ob}rNQf?-_Iz&-**PBZK>A6hc6y(98^w!oLS
?x*skY%u(sbh{fAQ)$^-h;i6q)w3s-pBrQJq$Vf}O8($23en^g2tMS1nTw?L7Lq|&}2RNb3y_u~ts7BcV*X3ces&l6yDI0+70^hRD5j_0;3;%N8Ut1iX$kB9
6Bhxu|x5A;dc?*ynE^hZJ(eOc1()dG#FT2F%QsGuDtJIUW{gt2*HMrYc%tjEWJt(a`k4fq>yo7C5{l{UAT7lEge+&?k`krtDCL;w8vb^jTV&W5Ko3IA9rLEh
geqIp5rCup;675wp&?U;P4if;JqidDfli)LBD&l%O{!_(^eNy}yb#5-EePB%k8BJb<=GJNTy{n^-SU){j!zxY(>QGVP!zTX<L&!xf>KQ2e>dS|`3P-iS8N|$
Vg>G4hGg!JI;hh=zs8CC!r)ykT(j1a~2g~ZDXP~#gp9TJtPDMO{{vUjKe#A@XVdEMZrZ{`ZDzazT$hBY87;e6~gt?k^09_93%mzwiwl}+Y#taW%6U^1OHD_K
yw&a4&R23o^Q&qg#Fhvw4*c(cyK`cb<1I^3;B<JO?L*etghbHaZ9r_S1)4))oE4ADqO7nKEy^#-Pu5iS_|-54)4)7yi>kLN^FcP`#dPoO81o@xqq=G#i~2~R
JWH=~c$96sN9BEe^~1t;G4V2XAd!C1hnW$l;9d|@LiwXKdj)QD;<TD|JD-Ut$^(%9$_(e(<gqNMG$Xmx4TkGtW}NQ^Su9cmY)Bb(1-xK0h&>W()S+%M370Wp
Q^OyVD~G3luzk>bh1Z#{dKxu*}V<U3@qW=}Lxz9f9G4~VFmmckO*=~0n9!Pmw8kq|r7v80EC(>$z{pZyYNBQL4gNw(!ZG=7~)zk6Tp&nu9k>ZR=JtkVvDAOi
6ZXY{!>pkq)7%Mb}ZNRm@NkHfQge1+4!%3_8mirC=&3FgL^%r6;Rxw+(g3!hZ0=mVV*2FKTm`(z68r%T^aZn-Zkyz6d$J+joUfJVe_jQ#Yw)VH8Iue>j)R*N
eFS=flB%i-PLoW=S`=ZAxRnRCal09xw&NSjmPaZrxm=S*!ztz8##52xXnNf%js@p&jq<w>D1trbkZ<f+Alf*qe-d;8;W1MVB-F0NU%6IWliJ)MvV_<Rf4uzC
hb<Q;X4MeB1pJN~ffzF1jiU~F~tK)c^1Z<7~t%V)K(M=Kaaidm^yZ#+G6GQSq9nY+t|dONwye>jy%G>UiDvpi`<9V)Jmqzb^C-VJbooq8C@0bUqBGXq6tHxL
RJmlJeb&Et_POiE%4eJO*Xo)tx)yu!)uL92agqtIu<CNl__olc$6PPy>&3+wIcFszsSBUs&|4w=H<X|`&t*UKB-^G6Ii!F8-uD6XU(eVaCUvGd4F0=6N9WEq
$E`CwE+S-|Jc#s*5dGv`1L<7sW&&}V>xkgwk4UF~mvJf6p4alVSYMubCl>C}ph<KWXl39^~jJRRjnmNkp!@irGw6p)gdpt_}91GYIuAK@mEaHGq8uj32STBm
GRYN^A5lTcN;-}r9px^!wtzkKg`<4zFQkoxCwYyjgJ6LXy2iIUWx+&Vi>t;|bo{rhem)7?yhxHoSb;go$z*7#a*i9W8WS9d){&U;-<efmq8CiCOHL*77a|K<
wJXe|tXyo#J~%xqP;KhC4h!<C^VWea!n7!uuczp~uWNuErPTS0Nbb^;q1qlHY?`1+7Lx^o}rpj*1sTlQjE9M`AW_9+gh2<fNA)8?i2qerO+l=aImFUEwo!mP
oZbZzV@`-~aQ119yp(bIbRW*_zEp*=RX$-E|ZK@i9mwdIDRnck{Q7hFoxtE=+yUS4*`^5i-kN@^l5HekpVIqWLB7~E@ai^cSp_h-nQ$vV-o5sp%)H;o?4KE3
q{J~G_x+r;2nqt;ETb5iZjN^5APuNG|{B&-b{EpJH<Dnz4P2Jhz?);NC@XH{4|Jh!Aiyitm~)XJ!mtkL`N-cmOgpU%u>H^<NYwLQ}P*HGOT31{#reTPd;0n`
o-PiDL2-UWiIIby}d5X!*ZpI!!eigw;gaXu!VpHH=MyR>$uJ|yk3LGYDZ=DvnS@OJvcd5!2^l5ay=Yz_cRkNTr-d^7NPv}p7m5H@YrlIws&`_qOs7}BlI1?f
I#CQ;UA++yKS?}6-G>YK@UL9Oul7Vp2L$Wm$&Wmn^ov$Nwzv-#t_L8;#z4i*nFZ)>Si;2o)Y8FVgAd@=kuTy<KpvIv0oi=?+eQ<io7yoLti2w&oco6gI-P96
JT=q%rI!eTe2+fF&ld_^I@A+HG0ZdjZkzqn-gUfZi+RgH{dXirn{GTOE;{SLd?#qF88gy;J@;5}LkK=s|x>HNvg@eM0d-0Hn$ugd6JV?UFH>XwtcS^p|5xz^
I#1$s2P-TiiX?|fZT_S+xuafi*mp0__)b64**+p{$|8O$JkPbBZGFdDT-f!tp&qiVPty9&~3m$&fFFP0|VQ4iu!lq1(lFs(=9j2SeXBQ{%H_k}lH$qS#WsE?
D6`O7PpjxR5;&i9hUd+I)AITLyv+xzKc*!DtF4_xa!nctcdZTOs>jy30?4XG9d%YEG}x4=bybHT4)ldb!z8@8hkzT;O+=X91Y;;z>+{A(*TFMl{mD3z@7r5E
wTwfqig=8;?%^=g>S0VMfojZ9;9a_8|H=2f;a!M1i&*sCelPS9qzPpM6CN#%@le7=Y0#|8?m4PklXI=A5M!C6q8A=tnE@`=>ZT4&#=?G)p%o;Q<ySb}tZ_iR
myBjdx{7xGT~yN6Z2T7~YKzH={Aa6W6dyN-}!C7Di_aDlvtSGp2K?(>yPLG1;lwau-2=)?8moEwMyAI{9nNagXo8Pj?0UoO^t;r0&qyIs7`Z>qS|PepMPls_
Bx-WnOTC(bF-j#^j_s*b;Ux6{Yv`8QUV&R{W%@JiWu>gFquxE#OO%K+i6&!zq2Rj-Dan@hk>9-&%$S&T4_p@9`Mty6{DbZ@b!&A;6IvPvy;Dz~3A(#{;jTM6
V$Nsi@<+MgDt_bPkkF8!eNS#P=kv3|y9+8OSq^-FQ~VK=}0b*E{R#Jy(C1Zj4(!#KPX{Q*0v!}VEzce&^5^nU1$?9Hy*9HROCM!B{1m>2tK{@FWE*1N|6>En
404o}0wbO#tu?m|TU`|%{52-WPMb6EYuX$ZRsc%|5+D+T7_E)+N0qtuxjL$+2cuBTo0)j3G#a}~aeQK`6{q489FyB2C9Gt&l>_PlCyg=QzJ1-CXuS^Xzf9*@
G}AUlROmE}&SJW&2{@<z=ro}%h5J$$|zH!QdLQZ-m(gL#SDSN8QG(GcykI%cXvs#jPogYtOXEkgT-*?#Tc0W@><`GjX459v`_G)9each=k%%uSu*W9T@d30M
1_K%+`rCK;p>zjt7M?oXRlnK{|s1Ohv-D>M0~yso|hD4c8__{T1vZ|S$YFrLmxk6UcU(89RSqW(Fl*YsxmVGAZu2^I{LpI5bBJxFN9->|<tlF-<~mL&jEJPE
=*TUL!={|t5wdBInSmt;)OZO&H*UG?cSrDN%ta^=Z0Jqla8>mA1Bb=-hM%+c<4H{yxTaaOS|J<(VO)hHeCprUfC9}fxEP5d%^)vECZJfvG0p}!urJXhAh@Ph
Wp%xS~mO26#ZTX|F1?O)Vg+_~^nj2UNQ>yHXot&|#_f)>T?P&H0y0s|JhVa`|cdHN`oyP253d{rI3121S?(&X6xy4B>q5qnNwjwpH0Z{JmL<J@(na9H4v!#?
e9O6@Z>^ER=(>MGNM3_N@%+|(~mmMx8f1=7%?SwD8!jvx;VLmxd~yoz^zI0PbS^?GSc7>6%ei`O%zn3UdG0ILY!6vsj4$?xNLnMM0c$|)eQB$Spqbcw%Cocv
Cn?gX`6RgKS3#}i8KUt+5+Ug8M~ExLPWL#%JYPv4HNN7RX(OIZ?_`0oP>mKzALA)JS>DPJck-x}H05egqA_0<p_=CpXK#A1K>7`DuuK)T&<9M$aso~+t6D;V
Jjw~58XJ6kKX*cXV0zmtCP>3SBnoK)FVH?=!{=yx*bLnFjcs??_OOlr2Wdzy=gT8(Wl71Is$jixpXK=SEW4k~(KDJ&p)=4^HHcCq9*=gVc5qNhbmfCKF@27-
y_FhAaV|EgoL+V`vFDMvlZk_W$B-*?J$k6G@p>t)zaH^BUbdYy+n2mGm79{01Jvw0X6uRzphGal-F*E00Ykd9%t=1;H*myPu$T9)gbVNdXXaeX|3K8lHlD(u
Z{FD{Ef^P*hS4=4m%11OBcc!|ER(&TF&>T+XhGKDzc)%WBjK()IJUP&-m(@OgSvL>QbjY=H6ij!9B!jn650C$AS3LF1;uNtEa9B|DR;@p)I%`RIkpgLi5b*9
vL=yAy7AeXn(`+H_#B3NHHkuf-`H(`Wg=(kk4&8<u7S6Jfx8Yo-pGM~eykoE>oK54Xf6`q<te)$j{y2_5xfTaWewI$sAWOEuUy}SWTt)pG8-sZJtH(v^V6Pb
JxcGP}v*!X=vy;ra5iL75=*O#*I59>HJT@h~w&BW%is1Z8k_WH(>LfkC-<*Ocz1n8-N1s3M57r1A7z2f@D%!3nuf0Xmuc)U~;nC_Lfok|dw=Bx7ckdZ>?Ic_
_&Z@TNznsYIFgs6Z-P&F5sR;tEny4d$0ecCXz`m|g4<>T|G;zeQr6-`wwrlXtsSVDb?+QY~MW;q0_wEBJ<9xzPF$a+&I*W0@jR7HTOJP^QDg%Pr~Uh(SSfZA
vWb&b3lozp8qAdRZ<&O*T6)}ir-(}X(@C)cZ+O0OwrrSH3c@&?t^k-x+v37GG+F}Ynk`K22>oNg*k1Ezye8N$66)#AmfO)us<@64&ENdipEtev|4Ny~}J^|U
Ew#c658dOtrGwX}OjvKDWzSwPJ_pBlShUJw%uK31o-hLz1g@&Lr$lRk}QmMN@nC@}HAG`U6foF1udmkZ@GxgX=w^tRhRPx?J+!>i)DH7=8tH#hfE?sq;1va^
plu_LP2>N~W2Hbnk2lce^?UasTL+2DKi`_tbqvX2f3_08>WKYa2uC=SD=6SJIM#P-8rtd_A^hhYz7b*=_-eG#D3aew9n%<YB{zjLO8h*kT%lGe|zAh)saCOW
zIc|#8Z7pD6pBykR5;O@LW*1c66Xd<Ml<6-qbzFi8K-n-9hHqPwpq1+UTBwb(52DR!efD`w}chp3PiP^H^;qAfZV>e}*zCH@{V)}TD%GWvwR4;2;9>>Cl@0j
KFzN%geS6!?<86uLj_o4gfvSzo_?)SQJAE*mCuzb`#CqNd)dDPSQuaokNx65JXOgls@c%v(-+vcElUUHX9Yul|@7OzXwERneEok)%P(MLv~Y~27o>KJsz7FU
_6n@h6>dZoKpNYr4q-fKtzjWcO|efQ%%s<X_zEtGzj(XP1YQo92`R`18n<}fGh6R@_HDqn078m>K>N(X=;wIqfIy7@KQUWrGDYRj7Wbf?%IRS$vj2zU3!Jm?
8L%N<^8;M%et5;AbF{yykL8{`kCU{dq)IMDejh%JuXcYo3wE=SW!BiFq)Q*W(pq|&%!rKh*KUe-maI`0-xauSkWOn*o%9u+oVr&N3D>t55Tmt}f$UN?P8qz?
zzf_+h`{_OQLs`pZ4$hpX5cD+q7063lSH<Uqqe+q8Z>{yP5mpW6NuSOEzosorLZ$oFU>A(CA*!)DFP&^PTw00uS!JWRAAGUBpF50ZRIzJ1J++|&U@ym-5S@}
Y>3%#E67BBT;j}5c&t$sg*Ch|Gn?wo_5-#vf`ZfhjY{M7hVN175yyBN-Z(Nd_D<AIHnN+)?>R~rSM_96O|FMEdvSYIEprf1ZD{&YegqtWt0eVAyy+x9i_L$s
?^sxTRo_96wv6;?P(JWhHT(L`BziR_J9ez~0L{cVGTBBgsWUo}KBZ@Xomx?alV5HFr?Hr&jJ1EL6ewf#G<50|~ebJ?7=({Z{FCBRljg%TX_rZ9jFzX39evuw
^&91CBc?-KELb74`_S^SX&(>x&OZzRF{b^Zw7%t*dzA5cFA-nu!F+Wz!Q^Q>NGSAY4p-S`0;Pv9wzF5XjB1bXr8uU_t=#0(4cwsmNFw`#<-?=k>2N{{u8Fh-
-)zkG09B~R(6m~3ggwN_p1gy=XLDWIs}RwLm&bACP}KU@DhFDXw3hd9ZmyK&$H!+IhCr+kJV*IrQ}lAQu++b!45;f`kSgGsnTce=VAIfrJOGp=1;(@zDs3<}
85ZL`<%iG9rQP46&$2Rl;IS^X08-CsWO5+?xR0m)=i^aF9z-%r@q${HV6c>7s@;OHeu%hN~NP`mHlCl<CZ1Zl&s!<>3aHz8((`9?*bjh<h2+oP1R7&rAnXg!
N2J|8ak`fVNcfBbqdJUry=99CjvAokGKxm)br#_aLy%b;v~e|Kpccnk(QPyzEAi#DDnGM`L0%pkGGBPoBJ3IF;bsaXV9p@X`;&Rh33f%bc>b1jb;z1@0`emr
pp$Ove?ul<=V4Uk%PZ=R*R!jYmjf}TcWe5JgOR@^EsyT?Q8odes|aPdfWu&$K3=F=9%elrLI#@h{X&0ZK;_B<fIapB4*|6O?*DtHHf@d8(COlJ$u-i)V=Ldg
`pB^FRbX?6OVC3&rL)x*kiUokwS8(@)letjutXFz8?Vl_-8^Z+(X(i>=(NvG_XBVd+$*YY-wzZ(ngz$$VO^Z6eRV1k3)kmDKj+H!|RhotB>*r>0z2Ne)*WO1
~Hb-dPc57#!1+?Gj=+d0K*2`?TOw>3P(6qhMf)qZPoO~;GZxmzDbPLC>aCNV#nETFF-!T7yD_kILfo8i%pdaEx%W{+7m2C=gj%$H%@_a5`cOy~L=>bwzN{S4
o{+Yixz`xjrLZDq6Yho+bg&|N7V=KIE|hb-%}RGZYA&&>gNDChJ_ynlShK6g1aE7Uggm+B<kdmk1rzyX`a3=S=-0nxksvxE_x)TP>XwWag@ztX@g6L`Wl&)Y
+uqn9b(fJR?kE4R<}nnf?5bycGx)@o2czH|NT3xBe&|F+lQ+iSCo*gcDy<+^#6YZVo{l1>!=X11`E@T}fodK)lu$2~tf;^(`by9r$+{KpfY<<4qP_0=Oug`N
4iRBy3Xr#ZpMeEF{MWt~Q})v8Yb{${-=)>?(e`T#?0TsU+ox<kObpHC{jH?PrZcqw2uDq6`?zMs9j5=!AuSO0L_I#HLp%ca9ww~5-HSO-w{n`Oiw!DjL~6we
%rA77{#c3rm?u4J4#bWhKh(a{c$O<Nh%>CEq!9@(PJt}Rz8FB0oo|Dy0e`u<zbrqgWa&2FWDvS0;8AMoBe?@yC;S#buv%dL1wt*8HzaZBlS7HhAE`1IiB^<r
>P-_569G_2RDn^T<47v0S>nnSP7saw)5<AJRo^{d^2(B+ROI@o%=I&VL0pEYV|?mnfvpbP<Z{0NW|(*Lm6KzWOcNty#YA{kFig2Fr=WVx7J9pMLf&&tFuyzQ
lLkjWSt^X|L?YXps$!T7LfOZPYSvj^LINK9yFZw#GAqcUvYHNw?*G&-dW%&I)em*BUHucw97v}30=pq@(!$nlEQe6`!l8azW|pwp9)_F8(Wr7Bz0w+q~xY0G
4sKS6>|+;{z#zkUo>o6&ytI)eIob8L1J31Sz8U4$B|#Rk~5p1WQ=#r<<lC=?uKo_<c3?UpRLN27`flg@O}K8mwN7M1fSogO5yeQY=8@$8O5hpg3_?-Pap;aq
pC$5XO<&$spNGa%f8z@?w7!<(ay?A?CGUWpVTzVv^;sZ1<%vKbgHt+SW<Cl4X(P02$nl<5EW)!#Y#e=SkhoKPEg5gr%9E&|p1vv9k_McqF$6;v%uF0}c+e*T
;42U(XKLxg{M@=jHsAq_KHDDLrGiih2Th76-9Id(*4xBuL)qyJF7v=EEvxL?HjNMD<PM~n(t9cfr}q$Kg7{!fv=IsU&Qe>k<XA8a=2@%)UApYCKM`Hki|^_=
0?ARVzUuX>VSgH#F5wAg4|faD{o(Y3z+nxO{E9j|`LToy?je}xr2PkAQXC%6XuO7)GT=a6eIe%}@Rvo=p9w8)Ds3&W=wLXq?;-|?5PS-+ElHd~K8ET?YWUn_
&TDsN%+P4U0(v1LSO@FvK`S1v05;S`ge;N@vw#=jA!7n;l4iseeRVfHm%oA9@ag)P%@_8A;Hq4rn}AwdPD*88UKW-K%F$NhR#DYYWG7px|RaraNe9*4J!jbu
qm1{Ryu-@T3DdR9?;YvfVldgiI{ug2k83F3b>&{hvHbB^AH#k`;~YOaJfgRyudZAWba66W}%m{*y{Id}T)iM!?L@H5XwzlPs>a!}ys#{N{^N3kgWW{h7_()W
c;-NfO#hbB>Po8{b~9(-r~OztO{t>N(U9Q<JeX6^1^WLI6#*Vi+NI-`=dvg`fjjA5I5p;Z`<e&?DMo)fN>*so0&sCNSaFSe_f_$`{V$2>ctUM=;`gk}_w!D|
0fSG$FC9$!DHR&(xfdAAPyJhH}OZLvEwbi3YZU9P1tYq&OkV`b;{LZqHW{`^mMzlEp#aX>>eIk)V*i==fQllJHbS5k=G`MuCwRNw)<EzcPGDqS@;jX4atSue
Q*Nb8DwQ(^q+Jh#2nQs60Tll{_d6s?5e%4*ANB>C|~WC>eJ>NaKQc0X_}vWPgyw8P<Cv8JS@#^`peM4#t%c%E1K#nk;YCfIT$9L$5|Wk=#Pk^fQss%zmN-FW
0|CU?5u%fyJof1~{Jz5icE;%BuXlMbuOaNTG3q&43EyOI6|CjDtYEt1{lv+`EY6df4U{@ajS$$h5${At$V7xee1$LcFPn5*s~#}*}yx|csX+Z}u=p*EtH)#7
4h##-R-XN9@1%x(8V9MuwSzWnnVk;eYEnk4aAij@L$r`+o3ttVg4*<+0U`SG&{xWeqOIAq$;r7ZOWzl5WDz12IYx28)qNzW>l7tZqjap9~hod#^Jaj(deMU2
XA@b)R?qm9>q05JXdM^9}XivDYlv4$?*l`2GcPGUPDfBDf)h5n<g|IbgI3TFh@`05qM=SH=iHztL}D6=4Em;`JuEeOnVN#%UGx;%pv4b_a5HUP~N5ab7>R!?
WyzpA?_65I_4SrvcxN2S7{V^)N&`^9ONtH?ZT7<`S|)(~SoKNonE1a5lu(@++#m9fp0%_!5cH~Ch2U2OnAg#%diKcurvpE-9JZ#$L2MZV_teVjhwr>*V!*zX
?xPb^t3b3_O(P2yK_8Z$y3nl*f@!{p?A_)=i*@{EsR`RMhOuoLxx-45C=G2exkWqZCZA$43E$5%X^>cx8D#j%Zg9~m6e(|Mp4e$Op8{c;-B-L2<bFl24vzW=
)I;N&yBpXtIl<$E6xYDG<<OENnSKk4k((XQ>*Ih~)1&9%q}t@h?T^2qBqP%$)9XGVHMJdmI5VvJ*WqYf>9d87nM;@YG5UcbiXQR{L}QiE!xbkbh*R_#v(6kd
#5mg1~31)R^&FKk-{|75&OqZJb1z%<qHT9s<-SA&|YcB5{S^*Xn&cN2-i-I*J=KzjT;*Q^S&djcQjg%ppUfW@~Sqvl=(in9w>AG3GIK7{=!-9TpT><M_|p<T
2)4>tdEgI@Qp+I=*a{b|p^H8&tGVBrm|*i{Mo+0j)b319Y6hGpyiV#eq<I;u1oA5`x}$lZ<?O)dF@1^+R6?;8RUWKG1SF@&F1k!Zh<^cLNyVXf8NpOv%<xqx
Z<+xeL#f!B0@?9ky)-&8N#1dD>$_sry^4(6n=c=bB+*2vt|hOgwNAzcx-U+4;A<P)jcIZA!Gv&njr(<u7uMKAx7(br=;$-Up0{~8ZkORU}RY_C6k3(w%!R0#
JX$(2E~gQ>Uu^Vq4iBcetQvg#Tl7G9H<3VUGwto)ZF{cDupqRhez&+ojNQxjwK`F+o%qynUK4{9>`@1|{77A6myUXu-1b8;xQCWcUH9O2tJ&e~U@Z)!t6%a6
62^@kn&Cy}3h`}bnGc$}SbEZHL?<yRv2@Vx;lI2AM|Ycrru=V0*9Qf8OGQ7)YPN;O7)OqO02bkNbX%lIQz_BO@d3%eKJqu+fbk@DWbT+k0~+8u4m7xU7!F<r
JU|13#UqdM5U{2gQthvq7=M-$xQo5M!#HUIZh`CnmwcIQ7r{|k0fSuyu}%e$Yy(}w1tLVg3AJtDdje6c;6>-<^9ZYOYck)k604`FJM%j8tEWiE?1XoLx!yJf
)b!H*vlhiG;(vMqtXx60YVt}7WzzMB3Y8fJLOa*x`#7s&k@j&ctePLz^nK<DDZwdk%PZzrVngbS~2<yT!$<W5!EHTajm-k)M2Xlns=&8b7i1p$G`@-AzaRhf
BB7|xLOTh>em|EcSL(XG}0TM83W$IH}G`i-yMmWRLlA=>osQ<`?I+Qr|SK^{^kpnp4DWEQeS^#pCY6QjW!$NOyS7`CT1rk^GXUy7}s17Ex5b(3`ktm|)et>0
di!BV<H*%m$$MiI4Q-)v4LLHQR4j~a2PpQG~UQ5}ngcwDog6lFhGra;W;wugV?Dv<AU`nAxToNJRwwZFr?##-(PpX+MwjOB*YxJgz$-cFlp`Q=D+Cn6I@w!=
!Mv_G2xN&VvbLUm5FBypiSz>FRjAHa4NpVezHESO3>go^jq8@>+LD~K*GMw7`WL0}(k4krbWGG_2om*}4I0c1;ui(;wvMk^&hbu9O*69KN;?^)Z^e&-mWC5M
Ooi8}FwxqI>+voF)yyXx_a)8IXv65Z{z8uj+T#cB%H06*8N*ZMFjP2Z@&#oX-vBuxkpRlD*qhukQucORwM!Y%F6w@e*vZ8Kl}!;aR*>PWedc?d}>e2mmNtON
(}MH6PzORb&<lU;svWL6L+clEuSKlMk++6U<T(`<*_sNHN|<z_NZbp7mChNbR~*r7urXRC2yct>D3@8jO&A9-?AjE2$V`cX=YH_n)mEwCK)QQ1S*EEWffcjc
pxNGQGS242tKW3Z~PFs98e6vnI{>4v{Pb#H!|##yUmc#gRr@31=5<=bi15ehjbo4@l$d)U#9!;(QMC{EEl#XGZRfdW{b-7j!33)hzx&<P{P9`+XXZ>!04j<*
VOy7SG;1)5X_ZZp7;`^}s;VMWZNJz5NxC-;@<o%R_)`?kXU?z_|<3E@{;;|lVPYT|8@ypgm^Z-%Xubfr_%>Afn|@=6rX7wMqdwd1Ta-_gm|DNeGp+Y<Zpt#<
%QL_is9H;-SHG4*P_8)w9we5>ahI(4f*9zU8IEn8^EHL=0g50guK<_yn%lh`%_<dGIughRj%mmoV+bqTCldEPrBh*pKH^zi`S{W^B}J=wUumQEInH)7Yhkkz
4A=`R@0+)sgffwq4<<VyAeWp*evI-Rkx8oQ-l)Y9@<wPjI)yX-pAsjj(_=v{W@t);CG?Z7gh%<$Q|eLBZIGH{MN7Fa(&Q$IuHrg(V1DrFVPB6|9KVb*2i*AK
t@u<PnFhYB^fGkX~Hyw_6BwJQu!1+O=4!o)vIM66l8kN&V7pBfCG;eGy;1dJr#lD2vtf`0Q`nq8me<uPh(@_hEHNnN=ncJ=;m0>8ZFf0zXJEhW3Z-{`LdQ`_
l!QvUYh8;uP^RG!jc#0_n0`m~*WzHVCa%-X9=DJoa4f^k2Yn%lHC&BO>#>-^WycazEe5664=Lu$myQx3F}+5(>!H*|t-$K`Ls_dUAIZ;J5{`&-uRw?|hxZb9
pUc|@Dm7Jh;gv_=)Dx-A(wI9Me&VMmo!vJWT?hnXbl!Cn4Zf9KBgXb?;eNy7l=K~a=j9H4w<IcZv5<pd8V#oM1q``=IYI?jIcnMJTa;=J8M$UM3%X~V<N`c?
~CR^Fb~q^PKgFu9mN`}U8C8Ot7f+G3YpJL7N^J`Sd%poLm5BYC4yMu3;^+eTIw(;hb7pXQ;ik84Jyk-+V*X@H&>Z?Oi@Bxd(vIiEVVrPZc4qM{ji2END2@4G
g!M800&R$#vb4-?1W*&gQUrefCQQu$F<!t)y#S_IXoXFHg-SRG62mmbrZBU60&zYMHenE?#8-sIYgrl&RdE+-yS|M_i_03$^|r1>tN+B;lh+~Gi>nuSTz=ck
9Etd*PnAx0gc5%Z#8ib-j4VLnc90om2N@I~HxlMy>vy_B_lJ1!-b^$Hz3S}^O^#DL+Pj=ntecV16R8xcJO74IQ%gBQ>`QFG_swD9J;EBXxxJ}w^}cpVbPYu_
6RHIi;95!g-7LD3ZsQ&e0-aja)DMdJlReZO0s`349jx6IjQdOo*l5d86LmTkG_0gkFTaDltqczd?NR%M;@Ed90X#lZkL+w5U^$s=-07Pe2D7A5;@h$NjuO!d
UqdS&o+UN*<WoF<WPVE2HZ!=i()5+I&Kg$;V0|9HsezL3GBeP_jWHAV5wYT;DQu2+8hx$~KCv?PCDLTH;97j#wW#Bx>N;J{G_1W!KDeWdtK_g4V#Z%^!mx*q
fV%U#cOi&$xOWD;_Ug50LRKj7Gaa;MnXPcVMAnny70f<UiR_7=gT2W4NXHenk)D<720wq6|!@Z8;mNc>EfPYenhcHbLcP?E=Kyx%Yyrw+kci{j_h8Cmxp*6f
7<%1G?*JgXkW<hZdXpKN6&4%8w$*sK@@^2h3&ORe~NY!|7r@I?CBvS1VlJI1sF6_Rsr&+*j(2y~k8^7bkAL$tY@5fxb&fd=R3?|p+*&S`zWm_)zxxqgOe$$C
;uTZ4z_M(1YvGA+@aShAw12{39}o)#*PC^uKsGy7JH;K+&x#Q(4A@B4-Qf%hi6kl?nj9#k5JH@#fwDw29VEN{%vsBhyS40{!5J@;l4;GpsUVWd*_xM+lRo)y
h8*=28dYc-*-cW(b#kyUlP?rBc;yU%y_K7}ASp3w`i>hWprHqUor;y7~kRcZPbyO-n~eCX0qwHNBy3O}Vum>_6RdzOP41wm*Yy4P}RHM57um<CoBc7$=r#|n
N;Z#_;Hwru}+Jj$=;)qHn+Es(?gVrt_m!fzyhHaw>>dU)99QnLcMdvN|zsi>1@P*;za=J8j$0Ee3Ff^4Dqj}lC+oNE3c&q4{{UKSD`p=L;)fA`7rEH##21`7
xlve)lliT>jsvK>j4{&&6p*+aZPzdf9;(77F<E9vZ`PIS<fVmmel6*xQ|qZ{l7+E)7q5BaX*n*P=^cw^0>Gd&NmT8&FvyWpl_9lJM{E9nd0(=>J|5bUI<>Hd
5WAb9bAvi4<7$O6fhzl9J9#4y4YBosvuQ2`MbKp${nQ&~h2+0@@YetvzsJ9_5MOiaw1NETH<RpvQanMo^rcDi55<1&0_uZ7AyzBA9n47c#bGs^_9%}=*v1l#
iOxh?oc7l&wJiBu2TsXhT-<z<zBy8Z?o67vJy<_Dv%-QPGh(2q+Kh%XF1?F&iMGmq5JLx<?YsjZHLAlGlR7BMknamCl1+SEwPd-%%FL-=P;xi_;rHILWroyI
<%bNa0Aww?xaW?&Xkc~kPL3$ItQUTb${6^Q=e>2+R+`-qkexym?Aut`3P-nsCZaqZ2;>7uYP3|k(wshx4CPHY|yKm6fDAwCcJmDYzlJH&!ArS&;0%9d2e2PO
&85ux%&%663Nz_3)%Z1t7V=#{|BIk6aUFErOVc|SizV>&WQYC+k(@?@U9K?>E+PSk?%0vr;*=SDt}6C%Gerd;|wG;p<%6jzg-kMpd}I#<TWZ`Z+<srtn$c9i
FOnGWCy)3EKe^I5Qr3R+V~mo`GJki44QDeWpta95nl6nd>bmy@z{=pBE4Wo=aA0u*<$Oa1=+{V%Z_9q&H%0be=%>vA<&V(xZh+8g_mT-eVydvrLsc+c_ga$0
+@D2--W5o+e`Q6-1&zE3-nh5q!8s^-z)I&skNh$)kH%RKmxri9cWu-9z#`)_HSC!Hk=7p(~OPxtj{32Lbt?@z{2EX92V6ly*5&@9BG*C_4ywnvtyh5MQmI>n
zq@h9;+>Tg%tNQeC$ptFZZRU`EI=^yRoFADf)tACRlXKyS`W~iKQMAuoLR(E#YxD@-}QLsR&3Spim9RG_G`iJcINFVtqsZD$RPMMB<od>I~A*0-^vl0@~!yy
Pyx^8XXh)wPO>UmCo{1aKl&B7_Zh~{A0BbFQR#HOuHJQ?nh2HYFAn!(_gC(%7o3#`w(;ruHR7vf%C9vH^rT!L$NHrT{mY?r#mO+DFULu=pR6nF%?z#b6p{5>
oojrD)qBW;vC78pIozj!3AA~kStwL-4^dD|2<m<04^xC4?H6UiiwKR03jP~P`^=R<AN+PKI|D4tx7110h`8%wi+h!u<%4#r`NZf}5BqoFKLsXUX-4jD&}SqJ
;=*Z+=ykIux|=B6w=_s?KesoVvIoVVR4S@&${@2?g$@^^bvUhSeDEq?K}G}^yXEc}lFWD0l5{{ClHUiud)o4<I9Z>u4^7s`Z5R=e_*;KC7+zYVP?#bm!Y9t3
bS@Y~(T4H*K^oN|4%WFPUHElG#Kt@V5OB<pUs=qYG4n^-VFV2>lC-n2Mx*_GP<4bME{7mqYwy@F~};SJxKGzNqIl{k*1f-{UVs{9_z`3=<(SVn&hH-&}U!H_
LH9e2mu(xh1`Z4Ve09Jeb<5f+CK9<!=g^tHL@UAbyjG~c~Wg&WA!Z=dNtr`iVPNU`L5g+5j|6NC<dL(=^19n($YMz*<TYt}ftYh7Szh?n?jmcOln!)*!>)Sx
QO#4)!xZo`&HoPns660iD|{3O%$NiouPRQ=@@z;C!w^=8uDj6mcB8_j%Zsq@C9Pc(^zYUko-1vCeyyc-N_IJe0<t6C#mcbThN>t$;M)R9i_8P0B(6%Mp?TIj
C!crZOlj8S9WcO*<*@W&gQ$xWSw;wyrt11}f^4}!<~)=RLh0~|^TlxWrJgrUa0>B##0qp8!P@y(#%s&_Y@!%XE}{E7_pb_%d?ebt?Y3)))s@ym?oe%Jfy1FN
6PRiS_b6lpx;T0P)5f5rY>Y5r*s9i4A5JeT&DKx}ss`P<o7^^{)ynl6h7{HJZ$o6;w?uJ6y7l;d@*pJlKi!``Tss0sMn4<;9bs}(d{C+0T(Yc&{)@2A5VZUt
<slGbIv28#q{G=OAmV)cjTZ9zv7jz~w-@ixvM_;$)gET`N=7j4DsL-0JcckR`QM7iJ)5OcOMEB*9aN7z<+Bv}1&>`M_}<owiI9$7_<v;~SjzoV~y$vZIzy6y
>++8r3*&6+XtxTM^CRmBhCjl+O`@r8CrnGW6=b2Q!^D2I0^JcuVev+4TK=ZE7r;G61m0I;bX6`vu@_kHIS3!}4Jk~5PMTeB?jTkq)?Vv&2hkKShG`P@MXwNU
BzlF_+{MbE=PO}pvr3ex%-!J!nzVhRso3^#K^1=3#}v5_>ik9D^$E$CF?tesJQk&SYNb^j@b7)@D1tOx5(z9Pb?cd^%v#xuVl#1ny$?<kaY8X|Aj$|gD9zDI
}qw=+4%BA!N<9{B10*3Te%7s=wZc2lQx4TQs+)z^w`v^nDHvq=Z$FG^wbSUg2(zZxtgq3vCo&-KnrZ^9+1JNE@l!8?#Fvl+a;ZMMsZq#v8v?&IJfEKRSYr9U
NqJUCtz)}E8k-FyJnNYmXl@@xyBRv(9FBW@g{U8C!8``%lh9niYn@R|ch-S7DOz^O`kG*s+!3f-^g`Iyl!7%6Usl+5pWKoZ*|IiMRp{mWn2))%E({#AL?#uX
6~vPZGy_>oWz)0aN-xX$@DZ#U-C#ffVL9_+6s=lzDei`(q_7S&E`x^9olUG-R(0btr`2W-{?2pQKd^Y)qD9HV49|M^3j+fp%Gu5Qfo#I`nThUpF%9%Q)@hFS
P^knTL}T#3R`i!Bu#L72|_^=rQe-SEkMUo)7R3bS&@w7Q+v_`mJ!7ytIB!~do;USb&JSUgGED}B~{q}f&nmvW(Ek0z=++t1pU(YkXJ$PTWWL~DJnq`c0cX91
NB&%Lu-kcyKyz5MV_Vb%UfkN0CYx4*>nRD6<~lo%TThS_mdNEE|jP$FnIM&6x6{8bpNRxu0II*+0GSPmQR5D3yYuT)Ol`q)OmaNu(<?#rg@RKa&XYabH}+n+
xX!RDU~?1%g+hTv;s7TUExCwl?371LFbDHQxwf*Z_o@p)9U?%;52Lt66;RBQKtwHVu%E;wzUa^%|NTf(35*vCsEImdS4{PR<61J5=vJ3NbrV|k}8>n^pTnTa
Jf!Py8XSDRZI*sc-o(!e;nUJhZBb-6(>Sl@^%blIz08yjTGbV1OMIx<sFq-0qxCA4pie>MC0VgKKn{vVqu)kho>Wb5vfe*FO3#e2}6svl4E(YpT?yNsQiC<n
GX=uBBX)+paJ7)F19b(Na&&vAo(TgAgt$LBU~=XIdXk;kSPKb8HyjughzV9;JaPFV*Thu!Q;rm<h%R7k{!6;G`W1(O>4`=6gZPpt`ARa%pHOc$LZeAr*{QN6
x`C*X~k^>+hJ>F=nZ&_tf5r@?2Vv@aYslcgV1S~Qh-<?(hj@r5s6jd4B3e)~+`YCYoPsfnmZda?a{ZU3;oAxutIVtn%1cdk1@+n_j9dSq6_sOx+WrE2faKip
L|S~jW}S{A|HIuenAu$x@*vpLGU`;BsZW(rt0m11xF^N&7Mcv3EQ-+H9K@Gr910#L^g66s;p+)g=i7qJjo<AfQ)_IWWa575rK^|tL{N%QNGH49%IyI;ui61)
WVtI;7&U$VC-p0Yt{RVQnXSf=tH&q`*VKMuu4cfQ3J=r+mSdAZc~w|0FqJ1ZMWpj#)7niLrS^0E9`i`BdR5w)$=2y6=F$(Q<4-ICM6z(up*lJ0TjKSp&q5!g
phug(bg1Xh0agw`?Xw#vTq0(j?o2b<GeH`|yI;8=NvU|UN#b<glL%_=36r01<AAYVvBNHw6Iwz1lv1hMbwoWH%`p4$XPd=ye+Brf>f8eJ?_zUI>6!(SbyP*?
P0NS(+N+{muc02oKZ9J*&i3hZt4@wSX@OW49Plx|@W_P(fTnBNbz*uRYV+u8fjTYD+hU#wd`s(hK)^rcCRR&iJ9HCOET3pX(D@vDE(qb`MJ`LPcA=icyi41C
8b2f}t<^SMIL4a&f>)W-&=liMd&1=~g<;dr7-*`}h;yhW#z^Up%?m{yotLoFZOGhtSM)vS;U<_0Fce7D<U_Aj1%3{mC9wJEL$PVi+0CNytkM~l8Qju-oTT)n
y3<>BqjNmp&g?Z@1>nwz@K^$)6IKaoLJo%X1vP*4x8nKOQfiv}T$F3J*)hiZKtf9@%F{_STSmiKq80M9|=C@f+techrpC!*`6{HApPSdx?;eM<5N4?fDa(><
MJ!o>0r7}xtn!D!aO<MqLfPumQGgOPCS)YrH7u%<?tUp?VBp*rCQzx?3plsr6$mtj(&fDX@hceFT}LXFp&p*KUhiXL`NuGd*3p%ccFl=+kYSWEIjt#Seo>^!
|<g_C%{ekSeh^I^@0aJf}p-{T%x?oOgkK`$`GZ@+PkIb23`_I39<e$=1jR$9E=7gLQo&9m3aO@G$e$(}nxwD9%bn^%Xm-qF1-&iEFoouzl2U!I*|94<ze$3S
C+t%RA)>Fjz{i)4Gx-{Ir^_uTF$k9hP@>y^WgL_+`gVVPEGCb2Oy^C#a|v!5PIL*vMF?R?$L0b*DCG@AVi($%-M0L~Yq`S4(!`1Yf-H=T*Txnr9tF#$HGeL=
|vrmL3RKmG9F2i)(F%5$1MUSV());%5^npus2>G#M0z6328sc+p*vG={pl=pcPPl4U&;hrfl$=Wxhf;@$=a`al)L56ik<3o&}xOklFHk8+kr{(!qPZcGYybR
B`!UXIzV)rZd1ZlBgRyOVQ%xIWolAD5<+a@n^05bc0T#zjQx&t}Gk$CRE-+CqvS(!_CWqxpFqouHvkF&ze{dQr0q(f=$|8Ot)Zpq^Ph$hT!EM{GAcwb;{xl{
PUfXzoOQ$VLvp^af&`Ruoq#id^`iWKNA#kM|Jiek@ky%n)7FR9~_IpPay$*<eJjWgL{#nC<=UM~^ytDARFWK%7_GO99vjgF`C3L70PV1Ds7hw2PH+%D~69a@
g7=KbPgbzs<l2=ZxtA@HE|rL%=10&dmAv;01ERijAXa>WFhulYF~lKpeD7n4DG^|K4j2l6VHkSZTtldOB~bJ{@CPu*eXv8BCTsTnemIq%IKXfrk5<K@JX%M*
zT$oh>>mfbf_+)s<Pv)^G)?0QDvd=ni$`hST0op1jkcB~d+`rT$L#1c~e*H`+d2$USvC(s!d=B)$Q-U-w8aN1tDnsB_n8-D39AN4l@{@cf>BuWp6nqSU?R2>
q%pQKCcck*}Qdly!d?pV0c9jaP^WR3$hP)QEI3}@M#?-{jp6Eu>(G<$cRkxqYb-)nume^-mWaQe$*abM|bee2cu=lc_fU!%^a%VQ&dt|Yf{M35#5EWg$|oi8
q{=N=rF`vF&T=iISYM>n-oo7<ZE%J@DG$YtBQG1Q<{_1)t}at`To{J6>8%k;;$o8#X7FgKtTSW=0PnnT9oagR^<((LUQ>k{gjlxgjG6j3Rs+VDRSq>w5wgJ#
7bTvzkqrQqrizV5WO?=8#y4KbbvAE2)KH+x<}r7UXvttZqe7)QDxK%{ViwR;&PqsF}27%HGuTldW>t}26SOt$%|Txy@IbM&q=Ov&t@)W?>|yAY@-SM_6A(aM
0!D5p*TTwuF2q!NF92iUpR#I@f%_&#VqeB5CfFgxkx7{&br1-BctQ%JSf>U*~96xaf<lNOiai4^U0c@;eH!xh-tz$i{T##Y?lwbKyfJyINZ14jPh0J~l~UNQ
J7rpci7i&tiBW`9J6hizXuWW&mHTV+n@J4x1?N<S=(_pkPP{P0_kax^|bf(zC^;{i?g_}0vP_VW_%?dx<Yc(~K8$(MJvX8$8*=(A~PL}g2iD3~r5etxl@33e
v_tPVNkt@UEZC(z?>4@C~v*8zChol4Wa53Ip%442YGH3mQ<MlXXBcoENaXR?Jr@HDgM>aE(%Oj+-a8|U;=TuEGzZ2uHy3#F$1n{U_22b!iXkc>K`(GiD-;z3
KsrD%bHjrZf=9~~$u7CX0o>RZL4r>Z$a3o`0@v(5k|RY^D&t7EP{lvC|XZtBq7z~l%I^jsIAWOpc*6Z_{!V!39C>e9Pm_&xa;RwXeFx1B5JU#;5$-|TP6<~T
RC!{a=W0jN>UXbX^qk^Jhc2jhpuzbdhsPrSN_qR(_W?~G00USNc@{6sGJyV10c!tc3lOMC9LOG~R_A#J<t=>6Ie*r(@roYmC$Oe#`QxW9X~R)8@X{e)g?Ou&
gyq2)<}T~IuOMWeMn#YRPbt6RuCUtZ<evb61`oG8@sLx2s~pFP#CP!(<iETf|38BjbNYmZ~}-W4xx_8MWpaa=f}L#BBQc=c9NqDyBMUhGmwi}z1d6oqGO^4P
=*p!-Yc<%xO;&)$WT3hxj&^_l>AFD@U#-@0t|nb2*PwE^)8iN3q~8qyuy68dy(Kx(Zb*y*{oHyGgkC7$PU1`5JKYPQ-R{i|h*hDj>5yVfsiVrBh&JM?azf85
eMzm?LU*8zIF(X8={BQ8{i&Bo}iuK3CpvqvFUH1`XnabSamP&c;q^P|^nRoKO&*UFn}NEQ9sh$XL-xx^d$(KE6iFMROeIO<d(2fR{su2_d1?NeRI2ARz+#P<
A`C&9b<<H;S4jZO7RzhKz#8skZ2dFAI&GV(@g_1c?MY8xG1<O=FF&*zq4OZlW;@3mp;0H2A?#Xj`w^#nN-iNWd%%ym$TWtxGO8W7QXTyc~i&!SGY14Sk1;l?
+w_i*;F<|r(KA%1>|O<7QjnYixw#7v+s_A<*l?@M-=#@Fpfc=1>E*-xo;I~pZ1Sl%`m0H5%b3a_=2tsmg@377`h|K+g=DY;dZPR+cvr)<vxKY{VJu$zQ?-h@
GLjq1w6A&l~1Z;lh8$M80qwV9PQTz!G=u2ud6a`w@zVBD(y(U?-2(5pP>Tde?h3g)uF17e2#;+1!9bGVJ%`{pLzH;5Hvx?}dQBSjVWnP&e_hjuGhZe~YTWQI
gm_|@x%K0lm9O>*CDOOnrU((F2bH$8`%-n%`oPg=-t-+4Q)K4Uo{nVXio<uy_XN;9=q6}M67*#`&54ln#s%u73CKQ93LZ1Fk`@xV16)nzlA51(lBp}kppE|@
dPd~-mvwU|}W_pLXc?wolUQC8w_AAPe=sxUwW4`CtRhi}5eS$s{hu#NVMsx*z4sVZKNPQp*0BwSw)7mbiFhB{HY@mW>w1E*o>klu`01B*xcwU3~Ez}-#Zr@!
*L?nkkqaQB-BH~`F;@0Bj;?=QR(RoFS14Eg~$bT&1#cB=m!z@H2M+j#!>heftxoJ=|q8=Oh};zJhVt?mY7@m2oy_~(E5&zNjO7#HtBWv?%Ig*X0;Q>2OVLLu
Q<x(dIS1DOAt!+GbgpL|#{H<;#V1w%Cp59I&*;bn&Y_MMd)#GP%>enrEQ(NUmRUKE`Hyu+};HIG6bX<EFh(A=wz+KjcMD}?~1o8|nfYL=<L$Bkf!^wrB@a*i
{9Fnq!@`rJ+c@pewovP5Wy(cik0d&yg_as6HAgAx4BdpfxR(KaDG+Uv<pU{i$?D>~9eq)%8w_vZoz51Vz;S*}04+po;HmrpNICcJ0e@N9uueXfGbe(bW=X_E
O}Y4FImfARH;vwOYy7vY5t6KztYi!S(Z=dH=ZGCZu_IJO5av*0<Psy$0Bl@CH<KPB|$$M0EGyKv)5=g`a7uDHnb#pdI+Yx=x@gCNch6iA&U<Dl}xy$+@Gfi<
tL=01+XvFR@+Xid9d_r)q13h=5>5$ZbmDN43>@dfhG)C$~<nrYjv<Xtz*;4ugGXO_mMashuyEzCYB(mJU$)QdS?AB2qUI=}oM<R}(ve{OM2NmMhwnGr9jS#K
=3nB!D2W@y%W-44Ml>F)bE`l`*$DcU(JYjvIl4eBW2u`)Fr-)@fCV-ijCIU*N#gHjPV<2AR@t9(vBKc9Fl2=$hot?5#xeYxnrf3jkH=)IvSGOFCfOis;}7_j
vdWz%1RJ%gmluIIKCirHba_GJ@c&^#|ix+g`~baidLp6FHcZfObr{MIQEnU%@#5n~Y1CQtLbyZc<CPwqAwOSt)Y&`ztRXG@^g>3p>Bng|~xJ3J+`oskLAxXs
dG>6UIAzPCjwU+lHna)uhMFRc3D3_j}gtzNJ9)1#XW?xXal7jMD4td{Kbpr_Z1t5kMHXx<45cP}eC&*r(f4vZ>~mBHKKp4bz`n@rZxVz-DEPpkF5yM@DyUr&
M7aJ_j@LVgQN;lNB0TJPDvcyi&eY~8kTQhnlyma9SZK4IsGLm)~F1%B34Qfd55=BwLedN|I+!myY-N93aun-APBgtvLgqo%Sy%DkzqayK~4p5g{{<)Usy)&(
uz)X@+3-l{!2@zhbF$D3*EQ=aTcFD8f8Hvw8Ul|34bJp|3%K;t`CfL-6f)UD?Y%UrLqwy=eu<V(F{IzW4#KfkP}mcj$oc)yp2wYld6IQe)ye!MZUl<<l|i^x
!m>rb^Dx;@E^$D4k)y|y(wc9%PRvHxP~s`2t_Q5QQ;;cQr{rtM3`YpziGywfv?NO^?`-daky!aZMVMtPD%__U*JC{X;x1+-)owx3Dgby}{u2KIBX@hL2-I?G
#*c3_F4JJBYBVN~)y-c?HzcTI`Ug}DQ@9%G32S!KWPVH)rO=NnwuFwpsq9aBnK4YRX7tEv0;{qXCDdQKitr9Ono7FxwgcC8~uyI?~@mOH*#Ps6FjBp>P9HjJ
~IyrjUq2g)S_sF%scJe&crRj@n#m3ZXXaJ1O6#M8nIRGy8k@-3Wv4UF_R?>$WW)Ow#kwp`g;^tIOKa5<J<OT=c^@>AA|Wo$dZSCM{i#>05Asc250h!!a-b@E
m7az6B1E7NL9>Go4At+~m*fECbAN19^(q&6IlJJ5Re<EM^EdeePVk{ho^*jMQrVpk(#C%1N%H>hs;xEnfUtJh%c*C8H&*1A@jPAl*@QQoWh@qieCgO*I-TEk
OyA5lafsy~7RaiZt7a=vU2Z#4SVCqKZDo70bZcL$8$Yx+31jWSw52P)qu@OjZUbjq&@)_30D-)6WwW8RZ+yLWS|EU3k8Sz3d_sk_g{$Mhbez->LtW)sk@4h@
P%P|}m12kPe+t1pHN#95U2+oD{lKC%1dxYqoH9#$LKtBlIaT_bN0++lD}XZ1Fw92^3yYV~fW4nWLNR;3Yr@t08a>7NEb_feA&|HgEh#HLfm@iPgs@b<6&pp_
WWDwdD=^cZiWso{Rn+q!Ms8ad=Y${+K=-rMi$s7o4^4xOqnV=XF8gZezo>scYa9a`sc!?MGjG&hHGk-0~Zc|y4oBc?|;V?D|L)io5|!D>5g1P*yk&<6^rt)|
Rtg~7EN8xjLCg>fBri|%VsDAa^6Q|V6D3a#oR%0}L#*{G3Q_|ci}<Z0(A_eRRr3Y<G~dD|Zs^_A_WLA`Ik{cU$i!JeG8w^P)C*42%+PRU4CI!uUyMx~{H>Xf
PW1ELCaHSe+-71xmKI5!i@Uz^6ht|#}8Hhpf{c~?9_YrM%zC8C|7442mXz45xukos?4FV3_5G=GRkY&PxhqoT%L+~c_Z_QdTv&Z-AVoz^(|)NF<JtR8wh5M}
xmyH@FTx%9YgT>v5TLcKzl8Vi|}CdYx&21g1*@(OV{uQU9fjeqsU2CGHjR%*L8uAI5I^i{^h2aV*Jz2Jgz(RwdFfqG)YtF0S%P}@9JJFb1WD0sgSf|}o=B7d
@W=kEA4yiD}S76>w;<SRX<Xy~!p+fvx2O22%JQKPw9d>r5=rSE0ud0Y2pJ!LWWAy*P6hrHTM%y>G!Dd-p}w@Poiz4K(PqH44W)VMwZomSj!srQXt!~vNUM2z
TXRAa{vh{+v|pXp})i|;*Qj;qYdXTll854%PC1%F9hp96Z@nm@*ck!hV!aklEUMk~`$R0G~p6G2mE?fp=A&U?f<ErWUCvXR?}EHnO!>9$ai1`1sLyL9Tc4$o
D7``f#>FVC+FX(#|-Urz_-y=_;mQ;*QH!v0C`ps$f!0=q9#28XTwGXqz42?%5pMUg|9c>xo)ILtTIP{aL=z>4$L9Y#;XI-)Vnc~DqLot6LFKV4M{!~Uq}VR$
4kAlIIpvcCMR8}h;!O%?nzqNBJmD6F=Na>!tlN?diZ>9cS(D_2ES8-{o3XtZx5@#fiOd;5y@d^*MYaI-{PmDN-^CUxPremZ@fX=rZBQhPyCBck4z^<VYMwT0
oZHE6x~s6JtoB|n?UrwJ96iwAnOUg)N3&GiWB>UEl*3~0NvzGb4+0o}NO*!SW*Wy-|)<RW2dZv6bpfi^#E$9O7`@Ts+J+%D7eGQ9^$y}AHVt)ApLo^qEm6}b
EJ6!fV^|6yUHIsbn46LmEm=>S|*fb%%paAoz~Y4pB}>H`AO{?X2yCwAiX{jZ;{d1_XGdz)lWgDJ8Fm3uNSw31FgybqBjj)q%i-4kmdsRFu`*gSpdImEP}g{S
hMrF6VOn^C({-j$8%L~GgXsCIT+b!F@hH5{xj`5m7<fA=#sO6d7~Lx)s{yQ5{8dc9EMI`9?sIH>Q(;dIe1VywGdCg@fs=Pw3s^yj^xK5w@eY1+uaD>`YeW9d
EJJ;Jkc)>jaqm}l$NWPKXkTrmCjes1J`vY;FDn?H-@E1UwmW_EXbC|d@w;qYSRHqSS&?NP0L#2I#4I!S{{5wb2CWi%EAyPX)jxCn&lySbLSr`m1OLyxRQp6J
wfKzX|j8|-f%9hCiAW&$upnH~0ZXmm=CdB|PzA{TM)IGlYtp)!mnuymDa`ZhjwT%wxhtL)HARIFR8)V<B1Cdn1?zGjndA%?VjeRpZEK%vqs4U#W({;RJiY{%
fQ)f&1c>_J8p=4P{+Cg_>lv<^8m$%RFILRxg6TFKq9eb27Se2e3U2{zKyO*43GTdyq_gZD|VYK(@LNW@Rm`3*p^CsEVz^^SQ>e(%Sfa|`VrzRt*e|324)eea
c4S|#&zo3QbvIYXZbiI4ogazx7A%3fVGCkwS~c;zzRydMLj=m&Hg^u}$td42H1L-TBFUz@|eJYIuzsun--U)_~Kzb7?ybNHQ@kNKl{YtGyHeN=laDnt9y23p
{b18&Z$ISWwmb6jkfW%4NF*He+ywYaIkWX#DA;A?&h;|y&1a5WADzO&;tmF20O`y;Kj>iw;|f9j|sC#1atF;$+o<<jB-AX@K_$<Yg`_K}y}TW+=J@~~|vbzE
@|<fL;QYXLlxU&Z4n3c<ZU{hYeDTL}>;ZAdp}#WyWo-0SM)JP7CWdu~Qp8L&x;HYB$2?awJWvl95KrKOE=bH?)Zq{2Y~j(BUaPaEyq!FUW8V`oaP%*zXl2WR
Y5GD?*yNqdRt#pv^y?y`kr&LAv0e&)^ldVl@JE2EdbBVr6#*aZ+tT#L^MAxj2?1qv2rOG7X03QCx;lg&BxWWzg6cIS3B^a>MgtlZ=Fabe<D1kMrsF$Tj)m!q
z=vou^PttK`+xxHJO?0<1J^pmAtdgoX^($1Oo#j$olYp`)is+O}F-Z#VP^MuUU#%zA+b<p~%6K$IQ*hEdvi<wj31s%)}vj{=^ywM)-Zs<9vmJUtl9C`IbySM
hA`!By<gY#l8kM5>*JU>+EOI>lb&@6(bGpgT;@Ko)$myg!FblyY>dOxsD_f~)?k~CE8NVNH)lyl`|P0QaGZ*R`i!_zxIV)*1Gv+1X0bPveB`0J<f#r2&=(ce
L<B2s!nYao90J`=dLF>8anxEr8e>?5C?x`mqVW*_BUbI?NF8t+gZpEsIDR~{RRQ`v9ND&C9tq&$W8<G9kW9%MIY4Fcfw^T)%_&tnR1;*J7O-y|`|`y3-O^wW
cPl^xV>(6{?sBh<HAGM%%!+sBzWgLEFhgF2vKX+VQkpB<g&OW?eGW!1;o4Jyp$O_(F98t4v_A6~!v84CA%&A2^6#OD^Y>tcN>+3q*gK%zprm|SJRZWPAX7&^
zU$JR*^op9%=dnj5e+0c61Y8>-+=gc7nYg<{=cRLWr3}i76x<iO39uHS3{QbUW<-Jvn5n3K!4v<|fmhp-^AI;@K=qs0&abhM<1X*;pt=n^TC`+&9uB)A1j^_
8jL;*Uzr;je+kkYGGb&9-J9>TSX$D;!7&b$d-r*4+{%R^p}P~pKxMim2}%fm!eSEK#p30sd&_@a1;TTkxM2Y;u9E;}1D{it}!*0sZOoqoQ0m*i&t!L(w@(4z
?}ayM@t`f{yg?zvfIgV%f%Er`&M*H8Okk@M#EWk?<$xDCG-)(SUI{XW=*&U1}LjfNiJgW|Z1)kgLxo$Z35vi9>yw^M5!gcl-Qob}er%B^XX^k2JT$E=(9%k6
EsX_tC?g@gF>lY<WxNE2@fvGa_*PHIL|Pnyg2FrWE%r+cr!ZrYI3T;%9@R$|MeQQ$wDt1DjKOipV<ux5o?*c!FkC3tiX3>s2Pou)rq8KMggXQF4@^YJg=jIe
-%eEP)5*0un;WssX~F5Y0}uv|VO%`GU<Z3n;=@}};eZhat;v^lLmlzE_O_d#W2?8H^!wAn7%8_|98OYSIy9jfPOw+zEKyAyVn<zF64<(0$K`DEACfD+1O{7s
+w%ArY@A+=+Ejb_xaeUSA$D?dcXGTa?ku+8dgp6*9Gfi8+vE4jtb9rALjvBKFkKa`GSxEPrt;G$h*I6?Q7U)(w_PYZW$xRqQq#fke>8MgRl>CrShUHprU_@x
kYcn*JDsIjxgBDoqD+f~B}F>rL`*FEoi59o2Lh3r?Y8pj&3rBt?;5w0$41GP9z?5SP()#qb$t=DLz*LZsY*q*|=+ob3FV4;7i#md9oQL7X7V!vAL-7sQ;o`s
DC)MsLwv9juRaJ>^g^=SL{xz!40m)Q*HiWd0sx(z2-MfbBk<fhEe&llKd`rwXBSj{ib`2-dBCdk$%oig%4$=iU>#By(e`Mm<=B4wiQv>dMEP<reAKzvya=TW
u1k&pCt`3{<3Fbq!<zoOJ_dA2<(Ey-^-XM^85bx!Xc!C2J!VykDXxXjMoL1$o0-ou$etP>X=4k(dC$5rrtxiLu_I5%7VRpD!H^~Ad#y%83l%1u1?$7vhT@us
q~1-zP0oN8g|^gyK@+CN^xo64Ny&~A}vd;~@q$o6nfRks(h$sYm3##1_j<(6!Z#G4@pBs_Lx4(IRIY_LI1w1)b)&s2yDUnYk;E0T}ctD4lD?S9+7oJ0cJpo7
A1ACSf9a5W0lF}mEO5$biy!z0_j!x15j(5}$z3SrV~u>y8kOqG;Vb+RcqQt^pd!n00RPfClGWdk=rn(AugIM7SQHml#>kX-*tJp?s;{o;4JTOPHyt3%xsm*f
1Jht|g6nxPaepz8B@=!)N|wmsB>ed|J1sSURuuGgyspM#7WqL&){wS2sjJ-dZ~2mAOCPzu(a;Y%H&H8TctDfm<L;OAFXANB--KSFP^9F!cgEHB#7d_AVq_Q`
&^Hxhle$12~JJ|sKeYCW}I(wIA}+l2#k*=W1bKID}hgpN9<U^xsARd*lrP^No3vbmZ{zJF=__AwL&)77VhEU{{Xx0kge3r#O?sy7)@Ik<q11+kOo>f5X$Zsg
Zzl-QxM<?zY#<Yi`NQmr+W8znP2zt}jQpTVsHy=DY@1H+!w^SXWq%vwJ_CtPbspc5tyP$x`W9;I+M`C1xnDlc~xQ|XjYS9thsOe(Wrf7k$G>&$I$pWRy{TNQ
kK8gKVf1FZU?baX~t0aDG{x>q1u@7?iUuNJ8(u>bV~#M-h=WjhJcY)ZAy$$k3R?W;`!zQq;f{2aokU6E1ol5%Lz5{Y2o@l0<Op9Ej<0WPEvmElyj#leSIHG=
Mu>wmd#8(F-x<D%Zkwf4dKtyAcvC39>Tzap_fQ7hCewA-bNukq)0JWhKWOyzi~d7aGAF^%HZy0^p#a5YtdA%`A<$z@Yao-!RGOJd!?A(27`Hni#9SB={S{cN
Hw<>^13g-_>}6dxNnBII(ZD1?p9S(>V^$>FfC`#oI$E;(>#Z3-iS8z>LP%8T3Su}pVPC-muPy|fh`c8wO<HK<EPeHh8}Sy1%(3Ji*?*63z!w(&2&WCgX5-7$
PQ_rZDYn~h@jNL#&u@w|=Q55TgIvUy>@pt)tp&<S1~lAbiSc1SntRomR5Lb9CQ2GOmWkLa{!RH8eVuQ)_2AMoN^8-MLtL;A&&1MkIKBC)Ufn?2-)v7Ek}gF?
qOw{@ki(w&Ew)>`FBb5J{l%}=%Z8iUn^pP%}eWb!GhZpiwuNL(U*4|TK)(Z3|RRvE|#LePxLrB6I7JM)+S^BTR%3>%Jwq;oB*<Iatv2)D;LJI&|y&jf9AcsK
6Op44dQzE}A~e2vuI`!Fkx2bacuvz#(gy!O=2&7<49Pk~*;N)L-*diWVkmrd5VF05aCZ*!^FUGxf-gG)6&`jW?eR4c!_A3iy^3$eGW2|T+?MXSQ>(LV(Y#><
Z55QW&?E-!(7Kc0%*vF?^}Vu<vfoY(khhj_tHv8J4x66bvN@Xv13F7LlveS)D7_!QB{%@?zx&Th!vfYf5ccCASk)+W(J8M9V?qSaeyLX48AwTf~m-|szvoh$
7d1lC`&T0Skj;uff@j4de@{asFyTG8MC;(M2+DA>V=W!>fSd`bn^K*uKJbJpCbAGS0pjf>NYOU<+CbD1SHu8+XkJ_}D~ceX3UP1!w7T%3SFg1O2V*q=9gO(W
Tfr+7l{^byn$By#pQPhv%dC8u&6zjv_T`~<D(m0PZEL1R050}Qjx;^RXId3qt^=@P7wEy}+3&uhMn;p?yvl#1@AV?Z_`A@m<U&Pr3j5|_{!IUc^VaN%sAQun
XlvimGTYM((9sE!zum>j*<Ix(#`nsK@gvACk8E%N=S>_Jak=F}0lD~LSrSNtg@yLa3@zlHT-Lu1Y!g*N%IHYsj)=kY>~me9Tly7Zy>%a=LUAUGX6mBlppjJg
$kzS~>ndLX)w#jU$t?J9|u$yVM_R>z2<isiAoXLeTJ4WjnB*5BZCFAc2KjH%s}^;FqX7qh&syCrd9_90m(z+4#q*Z0xY8d6|s(anmABya}}dAi)*_dw;#dn;
vPo9~{l3bB{nLFfLyD&DQ_JU9(OYUPo8skOxv(cS6lrfvd^q2TuX7_HJS8(&}D4e#Ez`0u+S?gA@!8}Ni}$06O}OQkKaXh>oN@e*2X=HRpI6l+2X?NEI|Yx|
_S19$f`Gu)NlW4cR>s$pY0DR`bf+?xZlc!$#EZn=sPPfA?8JU+>?@Z<G>-JP8Zvx&7QW=COZZ_~%QUTsgN;B!7>?t?1!>Dfnx3!9@Jg}SqGO`5de8-q`>@{&
J8_1h;hRQkG17Psf1G`y*8ghxL;ECaSn9E?{a^taA-Zp~+ck*rIdy45fyMq_{N4&{oH@4P+j82b%aJS1wfzjifsvHnoDHz!|`*6P%%nf^f<gSNG$^WGEJPMy
c+c5Le5?CJ>A1IM}rY~CpXKfaJLtc<Ma{(5}dFGe%ZJ2V9GLayx7Wm#V>sLy3L=%5yxX6xca!8vzAOqFT^m_YY5BZWq?>({koE<O5j)F#g5-p#F=#MM$(rv~
@Q`A?br#ie!0Y?Xn=$*Xi7WqG|!_+ou@e4Huv7AY34cbJ|%Y@zZ|f=lT-!nC-yzF0V5)$h~LmdZy2;Tk8T=6Fny?+<KP^@CooKb}|Qs+oT#eh>J?Bf(bpT1B
z~o4*Fux<+>UY+KywM0t@-qF2Ti;uS1vkA}G7Mm*$kg|AUS<ip8YZt7j72rX`(a4)Xt!=lv7-ob|#<M%4M+DLJ>UK&qW>EC~G>m^<(<oW%5%G#w$Ppn+@3hy
>0-UTaLGwCWf$%BrsNp&0rGluJo+pA?c-wCNtDo1mEc=U3BRj2wA>3DvOZ7YDlFDdqX@-Xzwc;xs?@_+N7fMdh8E*}S@I2h41nS0@8UK#G@`7I4px2=!%>~5
yk)5&%K*~nt)LLCX}yX&e+X4)6-P<6Cl=o~OZ@Zv(zC~S5{VUZ@{z1I`Kg5VhGuWr$(Q5h(*E?U-d-Ae)H^I8h&x!SVrKIM6&V7%YuFSz}@C@bkz`n7B{t=|
E;@BzW)mm!97hCae~MLUfu?kFoQ#st-0mGiFZ)+`Q2IwO|+)df9&>dwi;c>o%1t;M7wP2TSaw{Pg(DyAMf+}C-NdwTqA@&so%S*Bl|-lR9UTK9EYU5KT+?Pq
ZW*!O};9tS{Gh^jpyn5t}J7H2zGS>LWdf8uz1OU45_n6sW%SSj?P+6U2Ou%nKN{_rH|p-BtAo}r^kV;V`V{3;aQaVruQ=lOq$oM5MP9-U^Q&laynqm2xXiHV
`&8I+8>3;z8+x;-j!hildzm5xtLIG~k$p`3-BWFbQWv16Oi=^k2x!@aPEUXkX2vAQJ)bq`-(MWfSDP)+YPR#|#E<isj=)T%vI;Zm{QaF5_}*X#~kqaSbN^0E
#uke5j<lR89f_f@F9;u{@&8cdP~E10dTTPrTr;$UHR*bgH=s#0gpTZb{yPj;V1{Cwqv-Kf<D)9J^QuR*&zYaJ;~0>B53^Uj-Re(@CeD~F2X_!DOxfBR`pGUL
2omHQfAKRY75MC5(?WEA7Nopx$LQyE~Z5oHeZImXwzrIJXWuLF9(46f{>I*%o^&Nntb_-(7Pz!qlYvzJwW-xb;Q*YzW_eaaJ1t#|_v85Gu39dJAFp;*Q>>@X
4rI$P|~CwsAUhDa+N_QKVXE;sh>QE)r8D0!Qg<@!}_l~!$NsI{Mw%ve0A^TZ&qYskLz*N;?9melng4F|aXg_v9Xx;j=xP#3F1byI9H=NaxL=-O;D76Y_KGQ!
j}ProIV^<~;;4O&07<kxz=b$SjAtgQSQ+;*$B*_mc4`Q*$=Yb5;qVtvLeQ`@4NgJTbPq1Ad>K{Cj!S&1+r@D|jnt)drITx%9OXY%uVMnBfl8+AIQLtPvy&&H
Q92!w`zr_arB=PT5U1}Gm$i;{-!>CSQ6`uUMgL+>z)4gG1w7fQtIHc(GXeY#N_md_;7E-t6)e)tUbS9o%W^!C0{Dh8>zo2;=*y4SNqaUC}Fx3fybURjB%5(|
`zE$1TsNnzyu(U6!oe>}LBO6=-5XT+gV*v<AL*=?4MTD5kqAZEklywdc&6g$!3aG6MK$8^?N2(loo*U#$W(JmqtqzDjQ^-+NLqH5B`!vw5{0f8-RwtK1W+Lj
>y;$0eVAd}esbXc)j(Re@Zgr1z1K;Mh!k0<1_EL2*J_W@Du8bVeqt&pg@vv#P^8@$JCr+>^1MNDwD=`;O8G1#(0&fdx6(1^S)diyA3IGO+Ip{R|`880^b{R7
!wR|nm8^)O`>I0A__3|BC;eiZK&Hg%S(a5G)w$+iah+CsQ;L3E<u1ppsDKatS8g}aETMY{C7ulprrH|dE(Mb3dINQS@l!<17kh+6c4iBgn(8}XZ6KG;K<$TH
5Aa^A_Suc>8hw;y?jR3%3rZwm08W{R_!IPvEdhhO3|ygI`+AHB^YWn7m^tY_!Rb56Z;SPcN@m(O%{+V7&K+L1@GYp|wlN1}i9{pwaUV;4|GQPE1D5J4v5{=A
3A&D}&vq*_vesMSh&^a@@KyTx$T^vv&UxiI)pH!MTBmd;Sh2kDc29F$)@?`|42wCSa%Ajm7bU`lP+0?XpF@b*@D%f4S}&#4jFtaaOOSRW}d`E%N98SV1!25^
@ma%QIQy%*#M{yOGtxX-PIqc>a>Uj=yuCInn;=I&3A_Jhq)qjMkPs@H<C-)Br`8W(HU+JCQKPjtDiqLF+jVkS0_KGGf1PM7tD&at)7CF>H9q=%nwa`m|%V(`
R26dW>~TQGXSpOOtFZmEmce*S~i@(8yx|ETG4%+<#hjD41>s2m#!O4NG#VBKn3h$j~x?l6K@`kq_rbaQan1`ErN*cdUtW>0Z2wABU73%#ib=XbE^>zNpK?nC
yXPY~<pud1jFy@AN3E0S5>J(Y6vG>X}B-$Neg-NuzQgsC5RKa7mYgas->qFU6OjkV-7kfYcGdV#M9&v;sXgU=p}<>o_?UQK=_Wxa*16|eVm;fF`f(u=(!YX`
+j1^1yr^)n`<3Rtc&Xx1e~EBLBnvp3y><45)J%)s}tj?Fj1WiK47QCy6s3w2u_clT0jHQzmONN=1MQ~xqfP6ST07vFbF{qh^Hz$xg<AE0k<H=@9DW^~AUZ{w
OE%lde90bhQ-dA(Hv?1Ho)C7(afwEd!2m{T9s$kb?9*QUPHnL|89Rt{YTo9m}l2OuGM7R|yH>=vKL-+tEqHg9{9&{R4y`$0Ris*Zj&A6TwFza)jDM$dA`sOR
bbVC~J8Pz9Dm(QhFXLnVv=RFF_m8DvsWkwG3%L{LExXT;&#ugkS}?|u7p_w5sL->j^xOpqj}%1S~~xSq|^v#of&BH8<zwxfPamVxm)zmmQ=1oTNm?iVNIbEu
xB5TwFhsf?OelDTNVc#az?>J6#$udIT<7R~0OMIt1Nr3!c}a*3NrrslNDiaongZ{1(g=Z?P_HfM+GgR4xwFW$+Q&DH6?T<*ZI0L+CG*>bZ)6u0UlKI!kZ`?i
01v2b@pNx&9^_2d>|NlW98%j^3akc<>48R7c=1O<%Ao8!DWPeQPOuiCvPwUi5+&Mx5S&J>o{{cV^|rc`n0&(`?4oV#B!+-wUS^*rjVnbj}96ATVW5wKaI(!I
Eot2Np+9|TP<A>=U0pJw|w3M=lpuI+Y0t5(JFmpDv@ly@2DF9a9%-w?j|;j3hspO$iRxT-PZ+L>TSYo4jE<oeZd(DdhzJ{S0qnx4AipKmj(I#WA0@(N?3)&4
Lyz-llWO#)*8T_!l*F-s4jgL@(coP%6#C78`$RKp#%n%D7QIDW{@pzE=q)ajXSdh`s#tv8!)_Ukve|4h)gv}m;zWG@-mUU$N2(!SswuEy3e1L?^IQox%Z^X3
F+91d+<dl*kf8zew?!S$a@{cAGzDYO<F0rhFx(1t(h^<C#+qNwTIqDP|t_^^d3u-g-HN19yAik>FDPhJ005gL3xLuyWDZk40AEpgiOucZL$WXVaD7NcX-SuE
xsZ9VM9S`7<hF;Snck(P=G6DBjhj)B}a7E}O!#r@9H;w`n>E<2a=OcS{_Rg5%gJzH{(?L<qKFoz^mA(IMkxVjCUR#2}?+0<VtmHKpnHXx^!3jl;MgjylG=lK
eQiqk)qF^0?4eAE&OsZBf5&%fSKSlgObu2!cS5|8=x!0Y|r<p0OSgPoQP^%A7h)uy$+r`#0(Z`c0zv;JdJ80ov6O_OYdy;++1!KTr^r_L1Zu>N<NOi}-XB7c
#kxB?KLKaK7wW$Mw<H$ren_!qCASKHP{n{K<GU!9#L#{JuG^kvOr+#ba0T&}J3Gxan~Nu*K~5FTHVT$F9T#*2YmA5fWg;{c^6IL3^kn+b#1GnaP`H>VzKpX<
t8A~vp7=DBvw@~-7yU5y8}&%+)7cerY|Z=Jh+pjnj|JLl<q4b{N%9FgW-xGEaO?IXGlT1&a!Oz|QbNPBy)9qK9v>v7(nmVqvLY4g_rddp=gGzn23J(sA5%jU
07)?m!fI&QUjB;vHHe;#6Y^sEnT3b{8?Y*~3ziwm^1NkbZ1tDf7l?>7s~pJj8$w+7W00%M&uKk3YjO)l(|uX`Rs8TGa3^z~GIBAWd5Z}ne()P7!0WpoB_1}o
Y~%JE}@O9vw?7Uv1M+0XJ??!etvF_H<xYeFuh4NuLz_KHP+rU3nf$p*PFkCV*-R4dbF8QU;Aau#NOTQ;xv_17O{KR-EGoEF{*kRxFVOb#)%4htwIyN0*wE%i
>jb8*!}xPl42xoTIxQG4)tm5cgt>x@^d!)3B?9UdNo1I$kIMcpb<>$0qjTG+KbJ?5KgwI<dMrQdlbw&#8$%;_8$--1f&Se<eGiq0p5dKVtXxbGwq+kTpT53F
~oj~QZvve}slBVQ;6BeNZxxnU8_j@4V1DEN!O#oG-XR}cMztq-ABDujOF?>R8qe`E8?%1v8}X((yX>uuZeU{pBs4Z+UHA{+C)&-xKO==^Xex{qdi)?=s7Bga
1~ew|Z#j!C?r?!8qwa>v~|>JpO!f>`ynch-uzur14f-=F@BG+Hf_4iU73Io*jxjjZNL@v3rG$OZy-pwZ@@r7FiV7=ZLwA)kW0x-sT0!P@<Z{09M$Cd5aoOyO
QQ+LVq%xP2=Dl?h}1&KV86eO-tqS>6bzl(t2zRxBPJ1X!r$Sz+4T(<kFM`;Xy&!I8!I22Ci#LVxCnt2xnl9wpV@GKkfOUdK;+^s83}7u*DD?s=Asd^61ikw+
#(#fDyT2I%DPa{dgrGnF4Sze)kjD#_&5yca89*DNY->Ho#VFYj_jT<EI`O74oZ3cIh{JL~>0)`#A?x}6!Q18jG|VD*E=D1UoSD`YhKcY502dh$PL>)G!9mOX
#n=zjSG%i8!_i|<8fQTl_ceSaB;6`(CgU*$!uzP}v!H``d9b*5afU+dyA&h&o{m%@HDd*uy<!x&B@55N8)D_0)-#p9Oh2*5Z@`$1#OAAr4ng`9WS02a54s<N
%?_Ajh(9?bs@r4SbsYvX1T#oZ6fy;7|L_Bwd+@_V!_{tNcg2cdrwG+l%1|AzYq7JcKVbS&Ih=s$*2kyNs;d$FPhs7UfL#ho$vpF<J*`fk<6{_~JzWsYBkTQA
0%Alxba&S#PAbXm&#?~@g>l|qw!A&L!aL9g|VmLJjN^A?A*b+f!eSf!cVj63)Z5a#wQVf~vV!1$jds=#6!qtcXK)pyExc+OV$ZDfwSOEsnZwES88<a+uZjq3
F@(6c!=5H+x%1P@IthD4#X9kmgSA%u&Q@%VHh1$Yg?=F7WtOvtPBep5JHV;IDL1gTeDK{lxx^|*WHtBu3Ei?4laS1#^1!`AQlaC<Vb_n*A3XTAgU>bnq@)aI
T_m9cR{hcLYTTnG#3OJVTonH+u2c6xb&ZKnKot=;Ota!%A2suV_15Lx(FyZ;M$ey$eI<w5q#hdA_`c>Xu!)MB$<U6B7;@I`K2|B@TF9-C6b?VshZzXDu*)qD
w!1ZD_O{ycAHK(z}#sYE}@zrG%Ss4v`M1phb8#&okz`ldNW<^3gJfo$Sn7S+5`?ksuuM0lAovr>3UUK3>UfqS?RB$K%df97}O8zm!ot@z8klv=z#>nbCjE44
icv~sU%Mx`Qq+}_NujWC+5Tb&N9DN0*~a!5=Otx6BpJ7-8IXDDo+EGTmUyzW-6e13Q+m^fxNjRVQ@ye(`)8Px6PFJ7p^!W8C|wYr@R;3slxwQ+cU&7*S-7xg
!%M9uC$hg$wy^;>Z(1e4>%os;1T3OMRN6L80ALlak}KB()RUtOB^xtv*HA<tJg|32<l>-;V%5#ECM7m<I^)bRlkFE8{LZ$*hv!Vk?`Avs>kg&uA!I2x(6H+1
W(wr5SPyAh16OB7$TZTs{0d&sF}ZwW?++MANOfh}19O4qAYc}~XYa%4LFuiJa?)%P6u=~<9~kGSG3e2Q`{Z)}726S!etw_>Ml369a!vNAer^G5Cdc&{dpj33
W2JU##7h1UC7dV!N&?_$^Gv{oFJ@?opOF6F3O5~_!ib8~;b#Q3-qN@AMu-L_m_k}ZeaxZE_zgZujZ*tBFUxRaV8Rc6PgeNLY;J+j9-)v=R``ja=8<{DzCN9#
2xv6{7=0{shi1DayX&Epz+Ys^)$S`~GoY{tErdad<l={p$ACPdM@$At|!sdP2DEbdL|HHwT2;|@36<Sg}t`lczi7rjpJrw;^RR=Qfx<Kd|)?8N`q<iAby%DY
W{0~24bu5(b;+L6C%-xy=_hnxY}#m3{mnE20pKr=U+Z}GZIP8DHMd%T-6eZN0L_VRex?X7;f|4^buj#JnN9@hLmd(RJu7Kk^AI7Ixga;XikhcWm-OBIq?SLF
jINzA#?++p?oQJwwrA%})qZxt`~vH;Gs^L2Q=S^ND_OLj>FLHa)^6&Y^aeJ-2UE8y(nb<<*ojah5JJnLwkhv?*Cat8!6w_8<9D~>~#j~A)BH*V}$Z`S|ze~Z
we8L3nbOk=ywOt;z~-6^jrG*TC*V4#7Zp|tu70{>so{BH^T<n8|?0>ywnEVlZ+H_&K?k~r?61bv#u10(?~k*4TRkIJzH+5G+kSMz^DshMTf82tM0bnY4&JKm
rz4|#Br*~Jwi3_p9T5K9m_`k^76MYR2|P;hpN)Bj%+(E9j?&!a$9s!dZFEoP&NAN`YXSo;5G;?HgT;)Sw0@245kx(=Cp`0Ca+sDT{ZU9?}XPlJa0eeGrPSQ)
UO?cvYkcz8Q;+v7ZIOct1@k%@w>=$%*CIq;>8d^!jVy)P~A>xR+uf5HCnf!;UcvZ52}#`y?0M{9NF^9R@ci~A^1_kXOvZ@HQ4mL6noS_HTp(ARq#c8<n*I9~
(mYOe}C>~e#kt8D)}+b{W_zw;j~@Q>I#x=j6<{Le%{PtX^A*}GZaiMU&c#+<wowTgd#ommweZa&KT6LC9w{VbZ$8(9D301#7ke=o!r7Wd~-Q>|fWJ5(e(xn<
AW(d~gu={tL5f|fmL{2lH~>as~5g?#Tu_o<7{`$|{2u9(hNyf<x_e{0&ZXI(CtM3(y<%=_iVw4UUHnfvi3^RfL58sBFzQ1@iV>7RRps@#m*Z~tBy3&O$Cz_U
Hrhth&y5u^ef{5_Ij8~Rp`X0W~HOtUMARW8C`rt22%$FS8Ml`uoGe)S>LKrTHG!Snoz*bz*fV3?Xib8XhU`ABZ@`1x^{z+5jW+$b+9+o|7}T<|oUGt6D<sTF
`iPJ#nQ%=A1QebCu~A4v1t#jng3s&*es$++MB`Mvc!gH0CaCi6a*YG*vpuA;v|CT{{!iOCJwoGNrS+E;s<<POoA0)cUvJ@w|urv+H<p<(WB;Z0(pXj3ZQN2g
u%$K{*Po-c@Z@?$(^VpaRqrI}V+Dpy`h<}j)6mWf=i8hYj7wU<q2ajjlG>d+~VlvGsUamM!|X<u}G!+ulL(Zps2jxF_`-bZ%s19TkVe9>{0wVdsYz4O(6)2O
SEBb51DHwelR*Lsq-$Zgk3#oURXs}~5gJ+BDp`|XA7-FBP9aq5hDoKhA&+INXe>ERRJCRX2@HsP69nJ+>I2+NhyzR1b<I`!UF@l)j$jEK`^{yRTcV&>#}UIN
@$tx2tVUDuMMTI)Ap$b8L*$+<gsZx=u-%6?{LU8a0=A9Bd|HQ>E2U$T0aFT;5LK=E|ZYpSjB>Rj69IW?}refq2>H3hM|zxt{teXe6_6qkt7;(9HO#h0XS<o*
Owwd&-klgvpJV5+ATwZd`9y(FHF+8Zn_B8Dw<ly%T23OT?F4Yv$*H(z<&XhksdR-DFk_t%F9?{M|EUqUdUP_Oy%dlJXsWbVtx9NtQ+O^aX>?&|eXV6IwI4L@
o<7QeWjoz>XUD!|j5iS<`Vj@4KNzAetWwSP$ZRks1oYKqTZb9Nb!=-CCW`ES4Evc#kMTC@8Xurg2@mih*Cqqvz~tVl+)PJapSO0QAzUZYQVG+X0NXlcWKiRd
|7Z3&4;zuD(%x2H9Vn%it1)SfrB5)RvfWcxM#sT`XI^Q%Y7_jYtHa~`4BO3kJ4gZ~?>XsA^y$>Vzu*<|xO4k^t40jtg1i%YYcL9>~<SYM6qtm`wNFG0ZjwlH
e7U;b@f=uY_x?JW-hc8w<F4yk5KNZz^<xyf4dsCb{|x68D4e8By0Xf!HP;PQPi4N9TW2-=2T`PiA)l0^+#m3vLTOq=GjcYN`Mn{WiBFdS=tzw0|Hf<6DVV4D
xYuPmykFc>yl9^*>%W8fOMcecn?A5r^!cTj@;J6M0&j6AVMlN)z3tD1br$5xE|W%jN-ntWFto3y$1(LIawdF!JefATgaE<q>N*v;$<3eh4(bF^X)3%ON!7v0
~r|KmFSraL*soAv71!&(Ioyly6^NXi%dwOk`-_XYU9GHzbZ-Hu{^MZ}YMcQN@ctN;BT*k@k4Lkz#A5P8-WlkH`IwEN_IlWgx8x0y!Kd%m`Zw+2wDcCTUaorz
DBNpeMx$`m)8O&8tWgFfx&RPzsV8ZEIVlT%f}Jn5>x|IPmGU-fB?{}5LHNv>i|3dM)jIGW07zBaSxf5VK!SKO$kQrO|HiH+_oo3AYp{-V^-T(O?5(^<r-neK
5vKGz+(-^&Afc~fy`;G(D6ZbZt=n>|n59tBEyL_N*g^{BUt_@AQKj!8sl>LVk;IxWH-Sk`L0kVY}JeWXbM<OznZFWtV!MT;0;7a$}Tw?DgGs)pi1JU7hN0R<
AeL?uzTgI>8VjW3d~_@XI(Wcn1~ca)ugt@@<3Q5&ru)5!M%=Ej-tRV}uEX`Tloe?H%Cw{qY>CmOy38z{mIdd2_b&23G~JMmtThQ9Rf_0X}?X$8C?JWrnmhR&
lBDawoOY)D(2(2#dB&W01he9PSA1#0?ID>XL-Sf0+((~hfKf!$1iWZr`9ujNA%y({Gf=+|F4pg-1Yw$_OlZMh&@)05>DwUC}Om+(eG=vC(pag&o9B6`6)7Yi
O8b^zzsWd-OD{(bjuupo>4RPA=L#pR7kQ-oY#pUwcLfx$1H+plSUGA}*M&b1x@38K$cRICh{yhCo5g>87-ufzL?^rcx>mb}R_@9x|P!yTV1>BaQkM(G?{)Yu
_t$F1hbDOH}k*AS+ew7T`7v)v!`!C$=4x5-;bf2w6@G05*PrBb#hML7V%3ADVQ*kV)~HomgQ$x^MJ#WlZpz4s@rJw*;z^W8Wd_2*mSZVei6r)Hfm%TWcAb|n
lRPUI@mAAx!c0d9Z&#0j;#WW&aufj3A0Qn*Plby-(F4V>}gj4D*nqxw15XGD9^+TFE7-ZpN5^hG||z`EVD|HYyTr+n`slEnUaoB(=lJQR#wjlqBYYGz{fn$4
VhH~QD*4CkBZpgo1!eZ3M!UWKTo#~L!z0jjL@s>D3-lDjoYy)O&$a6B5r-uI@E{R0Ec((uFJd!o4C1y}5*9;>l$|MX5+Jf_LKRF+FheP@*Kp(u3e-H5ZG7`;
E6hgX!@{dw(;mfv9e9(Gm%vd^9_G|z?wer!s!e}lzliT$tee)8t@(Y!m@G6pbwr-s*<+2JHf4vQb32-5WXJ!GKhf4H7T#Za&;s#>NJr(G9*;~jh0``km;0=~
;mKe@g^Uc2mxuwQpOWu$cvtKRI-U2MN-T-a6XeRTbjTgM7+-3!9D+=eGAkqz{nT1s1%&-lq;ugn(<Zd^e!%OemeG2q%%#Vd8Z!%p<EaQyKJH!SxE8mSWHv-Z
wy`pJoACtTGH#-bCfiiZLkZRFRSc3Wr^G4ykEyR$IK;2xasA3MtX=dQrX+CL{zRvk3oomB}qLa?k&WXV`b&7a-w7DBho5Nnnd#LF0qHn)eVDi!v)eDs03@!o
KFD*-KLa-*Shq5qi?&wIDlsY_6!{k1oPX1?@5&1~AtB+bou;?|5^Z`l!<@#;Bi8&N+0$$`r18%1pmZLIh@Z(^CrjrmU2J&Bv$3mCiJNh)h%`Dn@S5$yjxG5P
N%{;@*Q`Gm>+%dgI%Ume8DKa)oBb%D2IpIXw9nSD(MiPD443Ez(x;PYuJ{Cv=zxSg}oD>Ee;6R0<O?Dnr7YqlPU^vZea&Q&`bxZCL@^0oaEB?uhn6}tQR#U=
Hlv6;bGlDD0^`>aiF;MDzt>zAJVGG_<M`2io9O*uW)7NygzaO)s}eOdk;W|!(ga|)yZvrRK2kNW=kj}`b!{@3u==k)&#`p3|-D*Je>>+qxx&c7Vj`gomX22D
Zz`afYvcapW}nw0w2>0elnoa*KxPM?n@fBuwCe3+h&-M{rNRBoU=NHSt?t*)^5;e9DmPD~9yrSkZ_{K77<HMywc{|Z(i4C*aiU*-7`nGoHzDTDhmW5-MBezQ
v?NgIFZ{qm##X}$HROHNk?*HWP}W&f<-e=nsaHon?;uKO+OZcR6Bt18!5_EmGSmV#c<B9A1OR+X978}!64FaFc;cP{6@!>Ban?Y=;m`si}62p?M8cJ2wY*RK
xL)eyyk3U847I%rP0*53ZdTAO<K2ef(fj2=h|BWgXYU4HvnbO)P%NX(onKhQsiEz_y)cZ8Pr_Fr={+4-wF-#q<L4zH|MGakJjuSM*&A!V;|_xL~+!~YbAn{r
U%?y?4+hE~DCXX!*RetG3Pg3yCf*#`Cyqx4&((V>*CaUASdgN29upRm<=F+H&*@vzRS%O`N{LJK=4{}YTDt7h-HMrX@#d9428)8~WxS~q&<1JBRg{XFKc__T
Z$JLyWw-NyXk^6%eu>OxqpKG*fMogH>V^sbFJVfRv11%!mwi<>@tIaIPx2Rhag(7yF*9Pj0zP^i^go8P`!y%=@LRd}1C@wC=HJs4bT1cxqD?GE_X=)0h4*!G
~6|JGl#0u5K+jXmK3{Tv^^y)K@W_ti4KYt@Ry=yJJUYP?)sQF^Gj{C0S~mv>0|^LHHY0o2bV{r2X7btBE^g?jq_>4;0F@G@<=zgL3VWK}3x<Myo$SA-Ls@PJ
NH;r{eFw}aN+NGv$KX{G6E#y!<xLe|F7{L1RZ$NLD64)X8$G-0+BO=oBCQ+9Q91s;-T+NqT82C-=N##u=6)RDTRx8->yXa^%!E5|{_;tloiS@2~?;6cP&zv|
^@x`EGD4Vj;_Qbv?*xRlHu<H~l>;eK}R(wD~BYEuU?7j-OoFf#im;^P7_;=pL^t2rR!*KT99*!9r&cV(##J*}@b+ut$Pt)soD@M?)?VBjRoKbF;_@P`bRryj
iMgXnJ`aDeD<ejy~z>t95`F5G_nUHWEsuT5*bIR1#7uI27SdKZm;y#_bwWfzQtFM;Q-n|C*ItxoLUUp^gn`P$&Jec3H8t`a@<Uwu^>7q8OY=<#3Bs}rM(xD<
AKWzTS^!!ha4l%Y20V)dEY3nFyo6@0i6Za1k5Xs_vc-BV8K({HT0m8d=c;49ekdA5Cbz33TlP_O-~4Ep_V$_7Dcz`3NzwMf+{StPoyC1#~YcM`Ex?FA2)VAs
!`c`qEOB3aXTz1OmV^QiC%+~Q^Zr_5%{z9nrCo0)KGdmVoQu6v^?P^~wEqf#?|@xq_#N!!CSa`+lu5mr4mh)HzIUK8C|_VL2fBaOxIg)EZ7tl9p*7&c~H6GO
A>y4?EN?bhkh<QCmjdVVLd^gFD3&`#YRTShee3@)fZU(E(|vMB6bnJ?IV?KiA73#H>SHp20PdIHH}a)a*U`r?v6yD?zfxnJj2yK24?O0M!dPg`R7%d46l#;+
GXN@}j$f%04kcLf1jt*}R4+Ckkmk0lNN(!k3GGuEEtx#ur;ttZgn3rf2%?f}xV<~9orWxbhw1%rjdWv_Q7CTtQgjZODgry8(EzkgHC$ju$;P@kF)kQX#ph1u
5V)Qxj!%L{RO=r#T=;dUCbQvZ}P*8Egab;1&FhT}-9P%bx9j3Zja>0D_*;EC$I`SWWO{`z1XR<%mI5|(e{Qn5#DeN)Saz3L^J<kRk2*!YEuhMPl`ZLN6ZO{d
Dzf(<U&9Gj)xMFumq^}m?-+3o){Y4#>cWFzMgC8nFtu5L9`m^(VA<%(qQ|8C-eGY66L+rRVMM=98u?Yb(VySff+gL9`$d@te(qv*J2@69HKwA^WY87utqCD~
N7pN+ymjm7V4gu;5s=ow;j)nP1vo(=CJ)6%Z2pMSRbBf=)t&^Bw&-#(L>m1op9B3ae`dm==$csch{uZ7^svbAV>^EyGc;wA(pRR)~<ClG-p=kC=&TyhWoko~
jv6wT<P1o<2KSJzoYMgad`F{_l3X}YRGX2Y@H$hkj?D;;=q1JEzch15o0?RU>mXez>{`7&EoslrSZ1x-Vq@tz95cmEvDNQgfx!0&w4_bsQ@lH?cGg)zdkq(*
Z|HqC8))`bp0Fl^5xBlleB)nH?L{ja6}=dxq{zeWDP=A+FjjnePeVvU32FLDtd)(W@5|2+KF@B9bIi!NzHbQ&=xVMC9uLyJy_h$*^AT5Go2NKf{?9f9uwJdS
X3FJtl^5gLf@&1sVRlc)Hkaefvjh`c}M^z(9EV9VO#P%LbJb?dE75q%Bo-ezR1w%tcPu_AgEy&A~LJMEv3rl8B^>f|Op!SX&XY4RG<>&aEqqndWTv<Tz*Jgi
GjtC%{MD4_t#3q~#cuxqsTByhPRv*ObK*;6^Hp00nYT@#-(E@(43vZVzcVY{Vv4Gv<8PF4n4s??H-KGs$UwMCQ77F2Nz#YfmH?tKOWLcD$Bs@Yoah@e)@_my
NBccV=&g|@mJb+})i&n|Lz>$DV8{mbX<0+*)vtU>9-5-Y-`M+pxxjc;cS)(wb_*YngWlJR_!)u2l<;ZfiHh-#fa)u4EjhTQwpUpn!D+y{phE6nUBu(MR<CkO
f?dL6L|K0cMjj@{}YUrk4C#U8gDl`24YMs$<=A}qwya$N(gY{@{!Jy=^G6aQ5^+QacEd@#_K1}FERd}hG`#onoJAU*=C_eC_NLTqsV<wHhokl@o9uDET{%k|
k?S$%TzOlbV{^cI)Tc>1)|#`sf`A%2%RCC?l7?xownSVHyIyPbl;<^=%X`&l1C?xrktP%pb(q2JO^ngn$4dwcNPFX;^_z$Z3TIWL>h5SkTUlh5RXy6;7OE;v
&0N-k^h^U|l%ok>z@gdB6U9)27P8>`)=wFglRb)%c@u*yY%ckk;ih~_t2Br}Z&2ZbJGp}#noa?j)8rN-HnTCMf9qT6taK8)K_z!!izqtXo<INj^ER73g?KpI
vmqvdqO&4WiJZa^w4WTQ@JN<9O2UYD}|eaTfb_ChJoKze*b<7zIJ_dj_f{f99RuCW(8<D$M8RsBK}x@Mgh?ybT`UYTCEH-1mf0PS6%^2T-4nOrZ=QLnj%k}k
3zwY*~?Iez^Ray5BB1B2JIltou1)>$4R6gcTx^wV#H74h0}OoQ98nGd@NM%xpZk81BPn)6B8<K=P~Yi2yyWLt7;Sx;nE8?>xOv!yJ;YpadsCJ^GAXuwnv1wm
WH&@_FOsVoHWF!P%Lmd3wxMo%)-?J7-*XWJSK=o%NUo$a7%OiB~g${!X<;8ue?y&IiIG3c=e)LOwWzxb5ZH~MvYT&ph=+iy%%TDRBj(MvJ!SD&ID!~SGVW19
oqjtAwx=W;$huER;oZxCXNg`Q{Hb3a&k()K+ji^Uc@c$W0xH0>U;Dy<8BfoLr%=lwd=Or`-S*Nq6rN2@kHGRR?!p9nY^Kk`6oGus@R2vyl<@?YOP>LGqWlwe
BF{81N2)x~Gii}j87Tt=tP?a4}Ms__qQ&|?&NvB<VpY~DR1qvud8C~VMfR*QwYHG<xQZau8j_(<Lk7Z&wiWz^#|yP#NYGWz8Yg#NC4V?R$GwP#AC8jI7MBQU
h8**!DIlK$rQ)YsfWyk|j&X+x%NqZ6)muc&<vc5G#=n8A4l`*F=_B<9fAtQw;R%~d-`qWJ*!axU`L?>su#k-i!?oDo*(DAk1`A5#la-SqS#@@N>qG)0k^JQe
2c9asMTx;!iOQZd$uK_*x7J50{jcz*pX-E#!XHB_ut2<II2M9-)GF<caif9tryH^G-N+LZRgVR#+60=Qv|v#HddWO6tK%*y(n#x+VgE9T?Abd0#Xd26N5GCB
q=HRxU1ZZ#dBj^xJ+mL6Rtw2iyG+Fh`-x$UN<_u%@=U)Rn~RXWYEw(HC;1>9TC%4@Il?sxT}UM+haidQDr^EH_}2~UuZ+XC|B{2V;fz{CEx!=GIL8|c=0|L@
j2+3e*xec6B0VAdV&#s7Ku%a8sCC|um`!2G=`q6>8OVEQ7LV4`F)^NiTFX0zAI94`Y%$0A&=gsbf{wJeP+kMa>M^n%Of!{-wPIZ1@qF8ea%pKhhO5=-dG`1Q
m8f@TZv&5fF}tj?$LS;mB_J~d~;R-d*r;)or|?fk$$uE@u`)S9!NSsZ^b{8`VZxtvzs{umAFcYBdc{9X6Jmc5PJ0*$RCl&99}P0XF(cTSu)^VPvTU4f{oJAm
&q6=t6wR3`<zRA@@Vnrc6WGNu7S-10@KQl|Pm1QqY=AX%SaXOI-@5+nhZlHY3C$R?ZgOFnYB=<2mBIrUQe(BA(2ZaLm`3wM1$d;1x5W3?$iNXCkCsJSq9@1g
a<xNc2K6e8wr07gf};rQVQ0sFSL%qk;eu-kT!H7F{1mb&xK?0ensU0IYmFnma%v#<H$PhU5ReK@B8Obq4WHtPRdSn!}a`&tRoUd~37Zsh<j$oEeyV%<C`ok3
CJWu_;ix0|^0W<M%D<f})pLFf5pdYEawQ&`Mp$0L66LLwYD!0oM2cBNOJcU#bhFPWhF$W4%U-UMsR0(NhJzzib*aLUA;$9%IYZU1GqQlqOtp>+itEnXkqAwz
HAL3IFIOr5TsB^6QUf8*e&ZQ1?Vam;D=8zYv&lBZW5fZ6VJ{gDZS-C34T%Dg;nt}+XSg4?P<=)3rWe$wuzDuk}-Tcz=u8*4d$4aQ|N%pTp{r&%9kpP+M&{L#
;zK8YMDI5C?Q)W`U&CGrF8jniXXD~rANuG*-dQj1+$4<Ix4-!N<lSK48FaT+*a+Fi(%^Od4^OSQ2-*h{$eTz=#P3Kth;QH@%)=H%mUu<5V<I)t9i42s6QBhC
w8irxB+VOhh#b>XdV(oyBk=+aPvtYA=*g=P7St|(d23+E!lq9kpsUx%zeBFxLIp*)o25U--aP%01Q+vvL%PD}RO{k^B4PgPe7Z-rFW7q13A@Q2_XBW|(}$E`
kC98Qeq+FU9Na+#LxQ<Iusb;$BAeSSraJDgCD3ze?C8y`uz&^#bYE2S;wt5sh7K2Zc^N$Pz4m+$?dl|qr@>KS)9*QdAVCXU&Ib}mf>;2IkaCn}DH|6I&L8)B
KnDr|?P*rj)?>O<W)tXJG=(OO>$`|+T)NRg64ti3Vps*U0`6fTwD`FebhJdhh+y-*>toYjd(a^@{y?99zGYZUy-wqam}-PQ)^S4<J4WXwnA+V8TxOc?toH04
I)AxcTxyA`yn0x($mLou$UJmE;}Sn|KFSM-Y;3-+D^zz;EXcYC)1w`wh}V`SF@tMrRtTQ3$z6W^-w<=L{>8lCX`p7?%RA?tT%!r-C2-xHW<c)jvF)^5x|Y6#
b*e>>9j^f^ebFQQ{2#7_=XKB;|tvpLx>gZJzDyBwr(Mw+AJw%a^<$iBe~1sMtnw<T06`DaP4FJ|6o!OC{1396LNdWEV|NEB=L26>3gEnv3pPC=pq77CBYd;0
p-IY>(gPL`+DHQ#=ExfifLK_ibLx+AB+-J9<LrN134UDLWdQDys<$sP3Rw#M=BsO@q=Z(!*IJoUDX{`pp3U2Bc-jufw><N7XmgZj1<NH*|09~{27&Gm3OKBh
B6ToU?y-CwPSZPo)<cG+G6b;ms_{e^vbf|Hi`<h!SWgwJbwma9ZzF*qKkO>1g<wOzkZZAc5mF^0`k0(5O*1*7NgYfxi<c}uo~CXH{XU>5m1FzM-su5TBv$MX
9$F^wtsw7{wJkk_pu39bf@iC;&@L2mET2IW)Pk-N+n_wIf~HJ;J(c<9*8(}E_U*_%CILOunJ$7OZ+$@MWZE)c>p`@>o%Zk+<RZSwo699BqneRao^78Q)TT<A
d1QawC|4N*38G}fi!3c*+LxbG1RRYm#sD<$<Mu{a_?Vpmt#*N^a)8eVc9Qo#M~!&DNkj5(*w!{Xk9H=R=lkmVJc^V7;($>E5QQgTI<OE-#nF4kQkOi8;A@>^
^C$>AV2$-}MbQ7@C~4QyQaMs?fwFhrS3;a|g_pZGEz?n|yeqSz38-R_EYecUBj{7W5LZ?Cob&AQ;x3g;vW7*@Z-d4IDsp!&bh&W9H#N1dSh_CRe7c*J_>%Xp
GDUVrQ3A2eMa5A6PNLe|9V(=npeFyh+_@q6<fEQezYs~@qrSjGapORo2|?do0F9`sEqt8bRNMv{+DxJl6~UtbR(nS}B=M10v|2Pb=pMq!VgPk;Na*vf9Guwb
SK-m;N#17G;E9r0upALhHoqQ>O#?p{p6uGb#SR}uPOQTm^${Q5aSJ7&08L;L!s6GqnK)uURj$-HfSQ#H*pDvsQ^*wEt^&tdkpx6JW1u&xMrq`$m$5u)f?KH=
CuQ5rpGa1QWx#yPbl=GG{0@%x{DU1UerdtGDH`)jlVw$Ea}RO2>}J{Q2IS}nfL?`~UzS|?pl*W;IheT4`v<%sIP8trrYC8+aFrO-{V(aO~4yJ-U#Fyk{X<IS
ZCwdpvSd4(Sz8p&%C%*Yrusy-FZScZq~wh>vIP3SmDay{v%BE%Q$!*;R})CCSe<h(=06u8V%&8|RxXC^s<<WjfvhF@6y1|+PVMW>p)P7-u>EDrznL1*ss#$h
PfqK!>1<##<0*g83IjL8w$@U?MrkF<T=?!j^IF&K8PPOuu|Fx|eH^9MdVp5T2xfH5kqJ?Scvh?+Ol*(TCC$mx4f-<K!Hq(lGmJ8beKw~7X-*S=oZ<ueMud<v
!B6q!Gd2j||&mQ6^%)@$nYtLU{Cas(h`lw?!3bn2Co18fo76;?i~jw*t7eIZ1-%3h1h<E2pPtFMNuBEYYo-IL;;TnkhZ738VZxP+&<=m)iXcK1IAf+#2`(bp
oXm#xzFDlDaQ`q(|fBy)RTXgQ_S*3qrQ$^LF%gOOI+-_h-6H$88T#=E^VeVu@do8SIIf7${ZE?Y%Hv9(<-dk6=jIrEKv>~WcD`Ne7W^<po_U@xsfo;C4qIe4
yMdLX^|#EQ<vfsR|au?PF+bzEM@UEklxQ<mWO_{QJ(z-Tz3e)*k!cPc^bbnxMnE(5~+V$aQ&j53_0i6#v6>4VP-)6VNqbPL2~UOk<go!Vq2u!nvdE`5FaXSQ
d#PFUrxa8qirCu8~{4D(conEpITJ)Q`uzkO&=yn8%;s=4h}#bUd8I}z7B00M>YwiF8aEJ3~;ztN&y)@uAWvUdh;LKD|9j!7uKQUjjW=~>h=CYi^j53J*?Vyc
^b;F{VQOxhY_!_VJ2<VY)iIu%cRY~8%Xjy5S|e&}P~JGB;kT1&T4^|nRLgUs%+raN`Ddv9k)BX=|F5YHoWn{bm%AxX(6&Ubuv?IH=|G{!FF*<JOP6NUO3eE;
%0`@v&pfug_OPj|FBPjq))hAI+A99V8N?P`x|=;YjLevp&RdLlHrc#ulFDyyetI2jgipOR@+%Z0_EB3_~m2CS!jv4S-{?&Zv2ZA3S#@^AmA7(lDjrSaL}N1!
-FnsAof`lAp0)GICmaZAoq#Rj9FD*J#e59y$}Js9L3#m>{4+-GuZfAkpIWcU4RRGZpLv+1ui%gx7bZB>Z5$XW-dU*594B?$FoGatOg`B-ot_kaP&dDkPY?Rj
)OjOv@&@O6qG;kKt=URrr0WI*I#<@+O@l-}1t>uQwu{n5L8t^nI~OyuOg9YKYoIB<kUG<mO?zvskF`Z6|7TW*rnIvwm$sd-3re}v6`BFWwBq|ZMa$;B#khU0
@VS)O66V8|76G?Bl;QZ+P`*`BE0@T|?<-Pey=jaS!5n5@L5vt`{gv&8b?=N}Bw>hd|?lR$HXn%kY*-(DANzcYLm)ad%?Nsa!Z`UcR@?`*h`zTK88cvy~}jG*
qId425osuC|caA&rgsRw#CMb}m6sg?1O&tHq->_{ceU*G*1{5EmTq8a>jbuZEyak&1re<Kpc$6Lisn_=LCGQ;Z)#Vi1`*?k-J#(4wotO`?hISw4N-n|2-+Wd
I<*qBZ6#S5PG&cUd-jmv-<D?QHp+lT3<zCph&dFC-mSA#qWpTzyv9bLXwU~rM)YO}9wzP2RP?I&;C(S=-p_O3{O-Ak$Ic3?30uCY(OB6INsds3v>If#AW{+8
P`EnP~_7aaT5t(QABPMFq-m56BU)Hn4v>nn?BG@k;m;81ApdTqBlOxtj+-Q1KGe&ivQKt%4N6<cl-cksFCpQ`<kc4w;5SuFtTG!)-kT95CwgBeaXu~7TfIXv
Q8dorvhm9OR#IcHEivQuQajCX~H#JuVAn%Ng@e|k{sGy7QK=VYcXmh>yyq-C*`-0`3TrR_)Arbmi<6ss{<-N)=rtBWV>Im*6omJI*=kj*YgOuJLV{NucYA3G
jJq<8``RznKNBj*sr`<^MWzhEab&J+fP(7<9&ZvXkD>;}HphGy@4+%LWX%lsgn@q1u2g9d%eH%~|Q<h>)?>Tf@58OgCUL@OMI2fY>Ovwq|HkT-{7zxC<%m->
W{<o4FHHF2<c8pRWRa@!;FR)QB_N1u@ra++H@HS2H^=H6b0fxCLdSJfc9o|s36<PN3x?|<W~rmv!B_}XiQ5Xtswqt}qp%Bd20arVaXQf;<P_Rp(VS9cF2D&&
k>2P@O6au`rwA$Gcswp-7d%+hj{mEoetH+(If?;u*QmjeoChONOb{`uNG7-x|-x&m&;`-*8$_Z>NK`!Ms$CVlLXPNpC?AL~PJ{e4G~3*DMG;B#$Zok!y(<8l
|;TxWmUMBC(_)1c%OB9j|IiJ-6IOZc=Y6|$ea-OiKHh`qY45pl;2Z|~qKuMVCMX1Vk%=5hJStM;UFEJy3DJ=s`*;&52gXB%_jKrqeCu%%4QQyw)wa7Es<7Lz
PpHg|p8X9DM3C;AuC|K$(3fO6E$de#{~&dzGLB<@ab`72pc#m|dwajR8?6Wl=Dg5Yf*9qaj?8DufOt(7mmdTFrDi?0sbu@=(%-5;pa8!^!6&*;{E#YBAXVhW
?~e|7l#Ml1%2GguNJ)vF-B{CpxM%WdqM2l)sUm3p~dSe)=%x6qNj0TpD*x_Q@5U6RBmQpZcpl9FlZt%|FyF>vjcZmV{xov?2DFiybwa73B%?|W_a%EKTT2$3
LemK9KL<cQ_+Qb^}Vf&=5zTv(j9pUD*Mw(sb(YqW1#itqMcr!G-)QQ8*-NK$(ibAfn)FCVz3yH!%p@fQM(BI{mqr2BvSXr^M^Xd_k)Tc~~o%2|UEs=YXNynA
mTd>ZN6?@YIWr76hTau<;*l%oMc0j1O)XxB~(uMb!&#?y>^LxVB^YvImK@fH18dyb7y!}X|g`sJ$<_Y#l89+-ODi_quSqoGT=!I?6uETx|M?6Is48H`j``#U
kLHz%}3E`~6uJR6Hja$@Y5=M21Z4}lq^G{V+O=_u1G=<Orwa2#n1zM0N{=Zp&V%?28d9|TEGXJ)ylZ=7H^mVuJ<Y-8aWpkBD5rISZ(6291N3>h_kcu3}DOFV
5_=JFtZBgEUTkW*7>-BiQOa<2Qj_x_ZYiT6lOBe9hJ>H>-cZXCLqDOJmJv4V%lq3xLxRBqfwP5x@QIVv`q*saquxY2vhhVt=Qggd2GiKlyqw}y-=8Rgr169g
8$-Ri>MoTA;Li*NmFcZ1wy<@5E|AIUhK5T37o{e5Csb1z*Kp)vN*66s9<*}^ieD|g_7rmJfG>OHAxJ1o_=@9wK|uiG<b?05iWfM-G2&0%|dz@<Bz+$}TI?vw
L#`7DiM2%rDrAIAp2f`9%#f+OKWnf6%z*=$}PI(^*im-T^A`FL++kss;B>w%$$yBHLU$J_Ru-12&>a~nMpy=E5h#bgS<A2cEK@@(4eXMIVQKl8y?>&L%3NDn
nOz+xvAfM-*Cnu!N~;~?yo*%g`&GBQX%Y6yzaTP#&TxD<Nzjz`L~0@G36WqEW{_vI39J4C?dqa~1$;)&RBAX4bI`p*Z7ln|?}kAHcwTM2N+wCzOB_9b3l++{
FrHYo8mz9=!#W3CL!WKE4F9#{$;d1T)-4%Mg7m<A`)sf}jFHj2ZFHV1DR-?r9?PaM+r<yGorkdt2Co%uHV@uB-qsw6+VqNTLV-ugtC6<NdkI_|lZDYHQi*?2
mh*@GRvoOV-q;DNxs_{1!}k^91{XvU#a+4l0Ckbyz7fj<xN+##(C8RX^b6L_;TDEQU$5%cOa<9jR<2rW^%Hy<z6ub*L<op{G}WmE69b{n@)dq+r|xL4zm&$I
|Xj}uOc$X@4NF@i1<xm8U<g;5Kuhr4IXpZUd)$J7psE>&*rhCe^CYE^b<iE$U#{s6^*hOzYA(xW<7=reJHi`H?&CVO(}Z8oZ1ElA}Ln_ekuw$?uCbGvFjSR%
(y^zd#c@6o9;TT|l)>~6FCkcm{3iTB!e_4j*iZaY=X{xw8LUk{RRH9pTKUf%3ZkKzckrY~wFhf6h3QX8O^s}JcVbmNXS&v^sQdy`$OlP+Y3hi-izA9shPP7f
+dA)eCB1zCTtcWPNJ|K3yNILn@u*n5<4ygRG#pwsZFWRyumxqbN<!>tXWkw!z><@G)Q$+ftz$BPj%?`r4veGRWk<u$=#vC##Luiok28Tx%K<>v|RvybVp)*y
<#pMD#zp9HWEY`u~Vrp9N`-d5fqPLys%s_~B5Mmsv`^6fZ|cFXV6Mcm7w5B4=rz1D|Tv<&Fw%@?Yn@HOY!Bk8VoMC-lk!k44_X+9noWnseMuMXc!q?*4^c)>
>b5^-v0FZ%+v(^1%51$ON1-~9am6Gqz;v;b%vMh*zKMIY*d)V=&%w5`&yj2%(VCCB$xQJ7tG;B@kdcOOWl##zza*E;&;t0=hf=<d(w+ID`$PW5@shoKTDwgl
t!4(~KAF0A-o4o0I9^<auoJ?Lm*fK&Q3AYUhXy=<AuSIbTKTPY3%v(RZ4u0bZ;-_I%#$M&n5F7`h;m~G{4zcIS;jiNUaj`g925SG4Y3-WywPKb3&Tb;ECh&*
Q*?1=Zx)Axj!yn!gYsW*)k8GWO?=XR~sX<watbEIgm*=jSSqNC<Jo=Y%p^;f@Bj?R|y|8VxEP3!td+wf<x086y2LKKx!K{f#w#1-L%2q?RtqN1XH_QyZJnS1
7%<zAli#aVPZ-9ZS+(MhKppDdHiv>Cs_iO_&JPNi_Ll_`aHK@c@>sEu8mjxphJ`YjqlJr4D-qQuaV;>@$>EP2B%LXAm3x_t^E6RLheL*F61BjQVTHPPHZvHN
ir{POGH>OoQ|T@9kr)`PEfaK-AN6-j)gStX!W8r2!2mALe!P6ZE8+_~Qrm6J++XADbK+EY0w;a>5`2e}c3&dZ={&=*qCw%A82=IhGF2R)5TOvdR`$bNTuM)e
%r-rCX8<dmfoDHAujzW2jUov%Na)38MmzbQ&BSjL=a%13<BG(~tKlQ_6r&d4`c_qARps~hBkirmp5X)Uh#x$2f{QBG2-r*wR>Bg^c9cAEn2`lzCy%IRhe&+K
d4*tJi4-3<59{fAD6I^UhIlyaQh%l86`(ZRMIg@ypYhuzy#6ve>ab*0&(WVzE35H4Rwiq^qt+e(79Cmxk|lY$Otv|d%2W<@sfjuaIIzgAi#>lr*heAY`TlB^
>9(Fu<6mvS$l2eewa@EI(-lX56h&4GTH>Z`b_&cnqQg@)U@o8zkM_Twy9GxIFYnsc)jPKG^DC10SBVXm|Z^sn7fh8)wIx!jj4ADp;&V}`?~bxj<zm|Y+pq(;
u29h!>q_zP9E!-_bXaVzrEwH?tYY>MCf9J2p9TYW(z8!n$luWq`KAI*mPEcL=w>-?TB(gE27ECDU3Qfrki6|Y`CPG@k~2Vh@_<&(PJK^A$HAG38sT5Z0Ht0$
X5xgT#vDUMNMtt#gInz43GvEA36eRm#_zxQ%zWA&;v#>jm=TUWU&+;hJ)6SEFgZvVy;<|{vx?mQY5@WW+mMjy`VliH#;29y&J^?q-Y+h+91aQe9MNPG)E3Au
m#JuR|GRrnc&wUw|XXR8m=9VUW#4NLYiYw$<-d08(%WgV$E;|tQzr%T?M!*m1sIL&6c*iXfW)`>ghW=?6J8ob`)F)&w`=fUm;_dZd@Eai4q!v(BzDdOlk++L
0)p7&}SL|w`Qs2`1o3}$@||Jl7iLm*sqydRRcF?8BK8DNo8N7eh+s*Me7H(Bf_jrQfXI?~UzL!3Z%bqntcd}KHYncG>_ZF?bi_pQ=Zh9iZ;xmh}fzSHwx$s2
DB<q*3)P%|Lmvc~A$@(fS7R=;+o3SE`oM`&St%D&*XG20F`doozPTeJ5FTh4%63(vlX&CHvoPX62m+g{^t4v)>=<}I;R^%+mr&bF~wg)Lj6mmONw;N5m(O^y
MxO^zU{#RPg?9G-UP)Oy1TZUJ3Tjdo$dciN@h<e~8T{#Kx9PTh9-_)gEVKlZ6UI`(cIzJ1#(ljCEJO=jdA25!y}2w(G~&R*lOtkepZHPpI9TeO6$i-+ZubY<
mGeWP`aj{^ncJGk|<K2h;&h~C#5wi?}4j1=~eXZO$f{v7e4AnCFe_OjWzr#)xsKh&&_%i$$x9(GUD8bPBsw3iCZ)_b!H2)9c?ld99TVaTStR-m%}^i2NVT~I
&b6k8|#q^O~_`hb(Lc|U}8;FkLl>piGh{u%u9dsRB0k6|PjekA~*C{h?NU1qK&_ALI?D?^*1F8Lm^>vOhS)4LUk7LIDG{_D==_68Xg0Y83E%B$u9o{Oap+_c
SZ)>E+dE?;+v4hwgceSJ)_K7)auE(_j%wJqxvr5{_`uM5mNE(I-hZ*zQ1J+qO007${cl?<uA%RHde0HnRl?(-C?NF(tG*rOHB`<rTcRP}&+3C$Ww9zUdZi2L
_i;V>^5Pf90$e+!JVYs9o2W*x-UK)KA4JGXO2D<!1#qO7%2WR5MAs=Lej`8aRf4K`y!_Lz3;7S~uAsCq1M1I^um@uVug#rZ4WuYdUj;JoZ^RYr8F+CvA$)7>
3j7uF9d2Xm#TtQpt%o)jN;Sr5)E>v~=+#biv{HH_0l-YBW_r-|$rNp~`Wlf`ge>o=7P5tf$t3ERvD@h8W<TV;+s9PkBLzE|5{pw@%FHJvjo4<21^dMy!q_qn
LvG^JammF?ovr8L6s9k(zoTKr>E%nAo|^W1pTrJ;V-?L^uA9>c(n>|K>5BnL>^r+hwbvF$_GUpQ=l2O(&S(EXB_fw;068z?Y+pjIrhZ7l;8wi6D=DsetTMoQ
L5YWK5$(E~CHce~BOZCVnGZqqQ~1XbW-@q$Ie&tt(G1B1)`t0b^o7o)ajv^FsBEjlU;)g`*L!RfF)SOmi9co<HUHI#+%rCnSfdsCnl#7(G5uDNPicDBkkS^$
K;9F5F6aQt#NW{fah@YIUd?iBw$-%sA(sJJ?Kg`L&8E`5@UUR)tiXVGj#XY_XVQeZqKoZ7iE)yKsCG!6z>$t>MuzU8%=_|Dn}++lp^FI2PE5ALIy2c0=>IW)
z=appQ#t+l6_V4K^);jCGN8AX1r)aNm-zgio^xz@<xUU9%j86la9aBe<JLu2!qti0)Ey1(nhr-n2AdY#$IUE?gq2UL>ksKyELLNLlBvRIqh-Uvz`u*c2|?|g
g<Pp_M8qDu2OkjCde4eT3}u?XBM8r4SXRhtXphh^2z(Uh0w&I_IUZJn{;xe~1Qytdm9ni^DxwY3G-kDN4kf*vv#8{h9K#Vg|s-w1CZ$D?Pt0L;5^;&gprCI}
2wjj5Vv?xV*;tF^810DrtnEA53gDDgtC&Jr1*Pec|Vm7+btPwK<fFd27~5_4AMz}ehQQ)}M)&${Fq<km?arIY*zhZrs6ys|rW=i$fRUv7}L)cipGd%K9H!y-
R<7SlW85uN(<nN6Uy>-lfG=>Ga5vN%o#jRv#t+<2N^Uls)uDEt-gWL;jF`iSbg{RHUzI$A#eRMl1Z>}Hr&S-$xGIf-uKe6xt4+s%EHWTZ6IFT)*~T9g`9__S
eJ^C@as`wi2b(H8<Bn)qZCo{v%J%`1{LlqYTcwxun!#<`D<QXiT7{QTTAAWYJ*<aifQVFwbR(M9b<nmQVe)PPIoNkv)X3%;_sZ=E%nfU{jOVES<C)yUtl$dn
%&t9E_*%F=MKvUG0vYnfOZy<Gx|$><2oRyDPj=R5p8PW71Vg3<Vr-I;|QDXqm|+P`Mk6=<$Sjm?&oa-XhU*8qMqiS--(;nE68jaqzPXV7j`YGR&^OhW41J5{
uP2M=2HPb`ejgk`o;_73IiiCpJ?2&$vTh>6fW-+Cr1WVfCC=1fJHP{d<cxQ>v1^Ul=w$m?|tl5%IU2#qRQ1-Z9e#RI-D*47`s4^hLmFmUg@Sl_*hj(?G`x>F
kzdP0=%V`N`#@nAaP{$eL|+APyc_;$ZOZspCxJ?WCf`JccRs!fIM3DWDdE}NOp?9Pv{hMh+VPwSaMmE+k}R383-)yXEc`6Te(^@_Vzd`eJI@8|nW<I8kAW-P
Z?4k)hp(o5-^Fpc+VKHj!`s@)?&X%=rU>vP;VQe(fVDaow+NP3-ipb?RdUzH6FjE54IdN)#93&Zqh_aWL0dU#jWsSei-Fpujo>iAWLII;s?$NZ9y$`J#(8~3
I`#rsUnCK}Ztoz{f!B;$3hUmSw|c>~R)Lp_~lgTi6f+g#knNao?&{#Gxuh2Ya!oI=KRC4Lmmkn!d_&;5~Lp1O@r!be|Fspc+c_kr*#c-6@Xilb37h>>!SU9k
4vtn`|j)jegzo4u}6=S(|OgbJp25r*PcYkdvp#jF!*y8vpDqw>iC(PgSiM{T*xzn^YY)iw;dj(dD#ztwFD+@pXr6U1yF5T&4gFR|fCq?dzAj3C=;Ty9h5DU0
+F<MmduLwS}P#Af^QF<NaH+A#F6c7ZzjhA&n^$SCWKyUW+b^t-Je-c4}h&(hOkc3~K-Vp~FUMRh0G)Aj@xD%pCaT9R#x1&hsn>CKdOKTDF~x|hk&R<}D!s)(
!zU0tyHs=k(8yj4Oyhw8Ym2JT5u>`#6s=hSOeLjYZknE6wluiT_{5{s5+d|v0w&iJllS8n!5FLP$A3!|k>xNOv)P0+&VcCq;F9J^ujz8(*Na&;WT0y#aFi|h
w4P7agKYNJyNGxxt1<C5`Re&>O(rz`K^ulO(`zB$z@N{x$JL>CAI{XAL@hRs2{6uTpkeH>?B)`=F&S#KoO4J7VkR`A{K4v(64HqxreJ*<|eHf6yi2$(un^Z9
gRtgBlXHJicCf02Mi)r#zW0QPaT6%oVNrl_aYimU_V)N9Gme*9ihLEMNcNLM2d1G!I@xNu|Hz2ty`^XD~<Bgnt9n=vU7oBnSE47XnH&v&ICS8n~?92aMLJMj
GU^__dydfXH{(s!9xOTfx5h#JM~;^_!GOzccU{}R{UFjGnF$*ek5E;h}bo2IowuJ=lv-fWzeN0976`pkE)YmP@lcSF?s8M5*b(vjVpyQ$LGfx<En)2cP~ad+
1i*Oa)gby`X#St*>-5>g}S>2s>PwZ-;b+^46d0mO2XuCL{V4}Sc~<z!r52rH@BE@a8vZse&lb1c$iCWobAHf}@Y4}*l|jixGxT}VAUC0J@;_jqg9zvL||DbA
1)Sr$2LzJb3zO90bU_a}~mTg`U*oL&-(TDaT|8>nVNPxUGUb;f_<;SaA*d5e1sY&~Bs@5CJ3KiZAMr<exav-WVh+cvCZw<-&zmpMD%WKnxu@6Din$Gg?fS3q
5qkKF>X+bs66ee=!<=f=}uh{dDeH_KGipq0n(ZPccV@;#G;5rxo*UID#9c>DtWA_%C%ej1H>CwsP$4id%L^;&B>;!JwQ1C7Py0A8p3nzKHWv+C7uw@F}kk`S
rcU*h$wD9S?(C$rf}HFAF!A~28N=u=yLXLhkP4Z5&a^SA=nm&SMNJrC0ISpmOsYs!uIE5LoTz=+6MhOgbD)vpua*!>)p;vvDJG^o$d1$*?~SnJyTwo`)eOs(
4&JwJCy^M(b?maKTN8YlD3%*jW$Xn>v2)R9x?k=zN#Yb5K9LhHTH-|}9tz@~HBn%duUUR*z^Pd&G&<MwozWE#(jTiv>Xf3phPI&}V%|5PreGg7Do0=Fry(*{
HwGrdtwU}-{+wZ;Bt#4uX>XZu#(AVgQ2qPrGtug}8GO&6Gg6}p5#^XkM(=H(YzWWom|3G;m?{5G%DXvMnidXoDe{1EKZX<pvuCz?@r7YN0^<N5yb`jq&j!nW
{Ja_S#2I+FiNfWZo{i=^*cthtP@XfYhdM6tlAzYb*04pEW6m8@c+(@{NaxcNP6SG{+feLgSnXARX(HA=ts)rN9Wt)_0eJ?F(0?>%cPwk8$<Ky9+QY3~7ze{Q
DS;su`v16jcnZuzVpCMzm|&IwTSx2yNNBpHtWuvwdPM&AR`^(6a}+rgqUdo}+=oo7N?rZxq3;qt!+hVso__Tq!GSwD@_JDm!}QP;p{QUrmO>99wX52@>!XgR
GNIApxv6wQ+pjG8#J<4zmVi0`LU);d2tF8@7}W!eK3s1!kAI;YRi(>(2t+STa|5i1{s=rw+Z5a783$Gh5VNMj`pyUZfZ+;7p_^LC+uNR^EuOob(*cL_#r(~}
;P6^L||#Bc_$!>h06=cW{Iq&(!?d3jUL2W{*5yN(A|PD^#Ii~BDxH``C&)VnZrE=^3Oa2f?FuttyCEQwTYxOmt<INGt4@^l$jteY#U`jfqL!Z))a`Rvd4RC3
MtH6L%iMn1-q$BZ#&?o`3Lm+ZD&YqAYGT|0ex2Z8AC;NW_%t-Kz)rOySZS9|%zzY?Z(JGG(%?$zh{b|@Rok4!*#%&m#%?Rx!L)cUrGu}wLTyMN?Z_Ey7XiQ1
N^Ya5NnwXixmUe-s5=#O>xZY(8NtWiNfnHfb~ll0kO9|w(N4}acE!lm^<3L&kv!0x-i;w$-n?u^M~RQm{Be!p>u?B!#B;w$5_wJgCb>=%DFRQZT<SvzB2s{*
+(7esZ#wk@%jal^^D96Sl(&aeA}cAE9<8(|?=U<KmM*t15L`8+=LAvi7{Im1dHNpUD~SV@7bUA~T_HPFcoLDKhC4SJI>s8E2h>v5}+RDXXVyjwc$TcUd2@6R
kNH5-9{vRtwM&C7OonH@nPSEzP-!LZy$rnYNv+hx?VHXZZCxbX0NUOn>jOo5<Sd{OoW_3A-he=rKd-J<S}hV#vZjJT5<Q^qCfj*CE@n@{-bApMP5GiEtxZFj
xZd{e%P@q|>ZuwL9eUvVisS+%p@94rML(OMOD3B|cTMRswt#_~NfFP+KfELY{Gw8Jx5An%s0C_oV!9@_US<ay=GSUB_bMyXb8-mzMD+G!jBr0iPF9qg9<7Y=
j=l>IE9R*F@$mBTBkg#LQZfR#V%*KzR)SWI(OSLbaAfOg8@K{7?Sf4Q}fcTH+Wfp7%;LNG*%+>r5R)=;IYgGbLRke4I1o6GC&7@WzK%2$Dd*O}2q#!S8wHds
7ZSX^YRVLs1|%(+KyE?{LZndV0;uC_5<bsW5}C)L$#U=KPo{rq&7ljXC0Sn)S<ch;%Vhn;#Kg>0ww>!>0C%BfR&z!O~%?U~ju_W$V++xd0R_vaS!1e%?pp@6
CrTV(PR0pbLacl4>$aOMRh97xviuxac`I6FR;9_%{VdW7@yvFMk}9bdN}!*gx&JzZ?J$u3Uj<2d(8sMJX3#oyO1Pq}<OK9$f7;j(UlSad|R%Uw@>V)8H=#DQ
NNSGS1);V6ck%n?Yp%THN1Q{DO8^<4s0?uI#LYLvO`WT=gYUhlk<FK((MGpJRKPHt<htx>OI<?G6YUb|t8*k)mH=YVLtrP|G7uR3y7zm$A;v-a>vG<FU%u8`
+tV{|_9MA=HAl_pHy0$Dq1PyanXEH1A{M7i;&|Clc|*lChMTfi`h(_1Bb{3l)j1II^nOV^;gct=iu)u<sDmszZ1(5oK;Q1G#B8{T+t)DB(y!4cQP2QNufsaa
2Ng$BtNNUL})XNSny+Wq@(I}V?fXcyNbSMUmJ?Ps*+{?{jAZY-Kt=Js%J<CUd}tj;x}y6+Ip^Yl?BrU4h0i0{$1Up8)HP_z)gZS87&sLT9)85wP#e7Uccv-Y
<Gq+``8!>E|J2@9NrH;}Of==#SWmhDe_ex*|dEWz1N=jfHHjgD+mNNbhRceO*-Zr0{T#sBMs7XN{fpVOPH-2Ojhrf~Sq?*Ayi9Hb}iG?<%P#r<>jD+~Xg(1P
;+CDTRT-~J`D#a|gLHe#YL=fzLQUr!6Nl;_-t<ASox<$qV3`(Ip49$dqHQTVbI$S&H=qK&Uk{w+u@q$-bk0#<YB$3%4U{3XNosk8{v<glJhpY6{w`yRT^GCW
W5O>C`dFN9bZh7k8m_lVl!X1i!(xm2{jrNzi!j3iwx?<0brD648<fFKDMlu7B+T}+Qd&_TU%t-Jf&avUO&P-m^WO{u0hHCzk?ycXQ*U{4+k0(Lxnb^$@zm72
GF_=Pfn5{D{Q{Tz(i)G-H02xz6p!rYba(FH7ptM!U1y{ZkPqb(t#H||Y6Zvf~1%15{%OXdA-iGvn|R0f{_dN8*MI%F>(Owiy%Jog(cax|xHK8s%K0qopAAY1
;y`MD&{1VRN|gi(jL7t$Wl4fG$usUM!|ylF8R<~Z?2*ee$iaHht;@S1&8!zR@j2EE%A>=DlehK#xPvRID)%1d8*(Tnedk<9pGI;F|<rL;efY%|bRXaZj;Xqi
NVN5goQ+Q~juHd1e^)8Mt2$2mQ!TAk8L)xrlKgr@?s4R~!n;IY)(@%0}Je)rqUG`L1G-gw3_hs-@m?T{_n(;~1+F44CE-bUxcy2gFs$@u7DAm5i~mxgti7|&
pY{vc*<&pq^0qZ&A)9jQ+b@A4!$D&=8yH`-ziyKj+ujN*iyMoV~dLBr!CX6iqDJOFl7QYwc8*v4Pd_hqi`J?+vr&iw4MOGj01J%Tr*VfZwpyZ-0ghlF|FxBo
n^3dgBR4J~0m(GanIe87x7k8AViu^G%BOxK^IkcPCOx{@rwlt-@y%}~qk@YP-!n+hWMO>nj$_%(Ln*7E4_G7O>7zJs}feBS=Mk`kg}ymu}^%NIQ!K2El3{(y
3Gbd!-vZC;n=$i<vEtA&7wO}suk|CJVM)f^oV;dmf(?%&9NZ!sSa>Rk8wo5}aH;ILBPLc_~o9G-y~BDO}_?A9c~pB;)05g`Vy(xxhYBBz^?4f5I>{(jG0&u^
tcJ`M1C1}XnmjI|D795!g>PM~H3(x-pooc=fFKQXMzq_1wF!%Hl-dXw~(0oK1(`46%{H~E=-<)V}Kw*r~6ue=;$x~s!g&=mTgbRMNK{#TX4l{}-=a5TlNUpw
Ukd9n3k<xaN9U%k%l*8~hd5j*%J`@3?ToQn>uN^Wn11irUA^Mg^yi+-f3fK#Vvx_I@jM?NFoj9#Mxb!_Z0Y4;i+7|b%RhSRUkRkMdJ^z<bpn^F9b`%~syo%2
6cSyyZMxlq0cuIF7XwY@@mntKB9n}Dg%ni2n01`Unbzt;P!Okxj_+c>Vam7L^6!8>&|0ImJ1j2)pc{u;NA1LgDFKa~TS__40srH2J_I)!KiLD_ALjl%w}^qs
%&%vgD2i`C#J@7M;QSJy~LT-A_F(v~gkn6A()%?z{Mo4tZ1_F$Al{0_~{u$$WpkdbtJNLnAN4f}dlmECWwRIcm2a1Eoz&}LO<W{eq@enA1WpAysB)PHsZT-e
fgcS_fHgN)x4IL#2AH>n_-^i6O1Eepv)MBwqh-EUPd`S~Acqg|tluyO~8HM`uXNKcj8+Y*#<^YNP(dXhRG%*<dKb1pYQD0Zt(-mjO~o~n%ulHv859hdv-1Vj
f}nq3Rz9#CiJqp6;}$Cj)Tg)TG7{k#o8X|lvz*(lY?YPRX8nFIG`n8ioK&3mM5`1ZKZM2TZY&4>Yq*mhNKc235yS8Nu7&Z)I*vW-Qlri66lH7?hUT?r_8+<n
e?(Y>rLQK0g<{{gcl3&!7z_7YQj*UnRYbs@r&sJ-yEaGOnaZO&l7J~?A%?c`W*&7~hAtTQkAqn!0gHRTsM`IBvoH<uu)pI3F{^=q3#b5(!#W&WtUcmL&f+Vp
q{G})%XhXdlV+*}-VJL6w8Jn`0T)e~poo(6SFSFVi|DK?F6L$n9@<o6ky8-9=tXY=-+swq&`%KdJ)4%}fK_BEc~9?W@J20m++1BUnyPjhp4zBnPFt+0`fPDJ
}`BvCV+#pxE)+@?A{k>$_)a2i>afzWF~SG<j_=XzSG-rrlLAd9JkmPP-M->uGZlUfq>i%uCcH-^)eywVBpAy8pJmQ{IEafnW{(HAb+-W_!M=Y6lTZF2D6Nek
E&Te?|;mD}&Ci5KR)Uxi}pIBow!OCBfq@0u3F3?Cb<`WoEz=F_V-%-TKwpA=Vzu=$t#`5)>GK6UZg7AM3+ywt<__ynztsxq$0$&7;6rId5^m~7?#*G;lsYd=
Ek{+e~`*@YM^mktbM%kQ&|8NH?5wMP9GGwNm`RL_#$1)!J1E<HaqPrDPtOj&Py_kUPuu%9Zc@qPQmhw`w4`1c7Dcr8uu47S~T9}uB{>niP2@ne20?P3FP_;E
*#wy<<+gxf*8uUBw3==!(MTg9}pTQnWu2LLcelXvB^mP*e<&}_i)WgJp4SRusjs&_HZd|(&Fi_d|lkk9=F9a9*+%Gdp@)v`X1mx>b7f(x>j6qIS$5y>{>1Ss
FFc7wJw5=$6$o^&*ZA~yKJ-7_zOqSu92n{Y<0WPbU|z7dtAP=Gf*YC_7p=OP+<`M%7l$d#hDkCYq+*Xr(LC4IM#{<sW90ZoNRGiay(UWT&((`a7JqPciMedS
V|ij`K)Fwt%GKb7V2{k#0p7pR>`aZ~Ek_?!INHzxPjSvQP#g-^<_OF5|QLiI<MxutF{b$T;F#(&6fBy=yyymLnZ#-rUWU&;J$wMybpYp}uQYi;u9Jgv3^F`G
wV<+WOstP3d?e0If&_Vn@@^=)nTZaurKhFls5^RMI{Mx{wKXyK!z>eYwqOZ5GBvYFeb$hKNv<1frI=;7Y*{tt@(|B-n+|Dy;%wx#|Xz&dZvI@K>n{z=^ZnlF
KR{yb!3heUtf@$S#B_0$Eu0lu3i3eZXy8wFl})aD$i2T$xLC_YDORVoqrx>$p@KmLIqW?>0=9=m_4C0DQtIiH)ASNrEG_vP&$^8b~w`HiMy@*M6Bcg;n4zK?
$>R`3-i{Db-bm+{w6ITlR0HLgN~^Q)Ov^Ef4Ej5)!p#{(gL_XMj0eq@{ftFCCOgHjiA(c{@W8b~S8;K#W+14rz{?DQ{i<%%slnNK5H{2XS)6FA?))7HHHgRE
&j;^%l2C`tvfGw9#Oh|!h<0G!^;;@kuKuPA#HW%<$k7twzq=VkGec*hMmzA8}dI_pesr+*>y^R)k|#=?5llF#EguShMzzB<-kT(y5zhxDc<Pg>Mp2N?DX#ko
!P`m$ZVPfoA0G8!d_?x7svzOvSN$Mz4-6G0gi$-kc@5VAq4k<4j)0}54jy4qK>(Lm~5Z+)R5tlIae8-&9h-61`_Svr;@!~*sU0eh{0gx%;63B2H8_h*5C^;_
lqq^2*sg=xirq$<wouXHet+z&<Tz^aOEN{C!;O?&~lU9QAf(rU$Vb8gN?7r^Uqg?$0NU91`WD0b1u(yngWDv>_H<2~|T1)`BWvwL-Vw?6DU=^2Ah3$JN-I-C
q=5zngK+<&J_u)K5Liye6*bnhYVD8o}LhF(y8u$w>S)jl;6_97e>JYY)eYps5>c+PD_{bM@6-pC7ft(FRh#*Ez2)$wEey4+e~bRg8wUNRkF36xhzjza{pPT=
6>DSDORm%FTqeXxUXNf#n&z#s`<W%f9`+}l^?G^0s0tr%3fGH4-y)}r3pNv^J@y)VC8ikCP2bmM^#w2tFa8)ZxF;I>~JrzgnB*LPHIcyc>l<KBV?9_~8vSC&
M6HGOD(S*mnYVb+YgeKQkSC@CEW<T-)AjgjHjLC>kriaV(b!~I3%^<nu@yd+sBzS@n&g!iwnAzdN;XXBFZ|7@1`@2$6445gE^X!W0nfhgklF%<7X)*)hgQ*G
L}K{yr2MzrDg&)!#jJ6)Na8`1d2I!{#XRq3yy8(@otzC7SO;SH4q>Gkf$qe5fY67D&U55`}W%v>+6VZYn-V}vZcA@=tEcK1@xr|*H<tdy0$RO#F0s(jdCSGI
z$!53hlw6#BGC_=U1s(G20t(Gu590&YfMoZ7$<{QkGcg)M=bskr@zv=8Z8w;J2=w-^hT2w#4TKwiBLZjpcRtzWh*Y^Q^qn3WB=>jJJ(HQ4*S+3B%ra$Vml}!
4NDGu`4=GvPZ*2E6S`fxP7i;pTh$R>ODlkZ~?paI!w(rV1%f^ugFd|rSa!s;p`jsvQh=E>dQ`dKb-G#j_3^!?UMid1h@vE!d{9jbu>Td-!ajbXJXJKOm#O$$
LGtBB)9fq3ZVp<}Odd%Ls{>G7laOpPp%`BwXzPWn0XzcOU3+{UV4niRH=gq>>(;&pnr8(MKvj+URCQF?cl(m!PL_&fi5#rg~?PYsT!SGz+gD_uk9qxHzudi%
J2$Caxbop<)BK_dyWSY?S$prhW}5w?80HJgyf`!pwW-1|R^{<mZVZSP+Je>X2I;-Bx6Esu*M{EZpJU)-!+KdNn;v%SNi{AK=0LB4MJmy%WQhZCb?g}}3#xM<
q(ZPXoH_Tu6%fysZq0p=uQcgyvH`Cn1bON^DCo|hRaC_Z1JjquXs_ARC|8ZWQ8{|;J}AP{r~ZZR6qH3Er**KA&S-=_8J)|;y8B3fZ<kBp+KSevYWW}jTIO=p
wTt#8DCXDqz({wr0+`^u|7byu0=gkUpohc2Aa`X8o^UzGnPUkm%P!VmOhb4N24y8dUyx6RqF2hIL?ek@YIDsF)S8WmT=dv1e8W5p9fyOjI8Wa)UHR^BPl&oa
ZDf&H!3xevM+Q+2gYWw&%;rBP_R8qyVllg$;U=aZ={hWCz{f!SprQOK^@|L!?epLU<wew~&X%y0B>H@WTwAGX^1baQ{$)96;gVY9WiTjj$?2_Ep~d=f>68tN
P>JT?{ivYiNgyaQ$%_=y2!xJW-Z5+h+8<uqRTdaoyUs}AbaUU@Yd%#)L787T8u*#zwyI9Tkh{2bV!89}4s$O=;JOYVc^(fzVQb%cM~^vP`8BI|NS5$-#`Y*$
6hn8O^@8F`a2eVFu0RfJN9XgqCtBrEq0$$c^8oZ+TvK~);Lc*gLx6$xmU@0awa%+$lrEj+bxND4(V3WT0x++Rg!c_;UXSimZ3p?^(I@VWO0i>n$0$i2ZcshA
`l)GDzyMdGA-p-29t0%yA-G%J451BKZ{(|r)-9WCYK+kNGiQl{Xkx3P7e#`EFYJ*z&7zrpF4FK#BKUe;P(kJK&EKBMIWbH6^d_KK6a)WDu(DI(|u#ZYYpdLw
er{N*zR&a_6dGDVV>RRQp3aK2tOVkSj(JZN#-zQXhV(3|%3ZM>>v?RYtnEuO7M8`p81dt<o=RIT1#O<Lgea9fNwCI$`a<kOnrg^8BEe^acz?6+DZumGs-=d`
TVYYQx;uK7Bwdc4O0mPDmWQrnbn9sl8je^)o#7S<1S)d}~)d)X>U(f^RYEN%<F>3Jow&v&BtDkw7o|2B5`qIBX{Rp}phk&g#L48TuoWA6gOC@!yAbxr#>`(E
_U?>aax^s^gQ{lcVrOfMi9zE9u&@gM?j?|q|#v|0&UquZf+T@?1#`gs}DD|~~IfWFypa?hh1<&6B?;eTWPouR&49U7aYUINeWcs48jdzF8eeHq?v@#4qZyey
x$N6sd0F{@eUj`tkMBd1SBJ^nh(KeQ`x{~2*tqYT_lktnt1kg;C8aFhJ2G6}<1umJdk9{-F~Xn1dzgP(0y6RJV;Irgc0ImqKvWWHIoH*eH<>?=@xwI%0^4-{
hi>#SC*PQ+956K99*5tLTm+pxKZTWBLsz1~?>b~xX9*LZj`hUb=oG|Zdb@fOeNab_bNO}JMU15{~ESUHYIi1_(=7X4+lE^KFE7^2h;8lK&y^BTrCf55=IGhF
w2;Fi0ug?HoKREbr&gh&CR9go{vk+7SkwnI8wshikW3Rd<dfLuJ`3f!(J9o{{B^L?gAc{%p$C!laXCd93@*d1)lRImj?JlOR}Y3?^GO>%GUqg{yMa3D$hLA(
BD|MED7s-5CMn6lff`zQqI$=Hfm^DrSqn0pNF7CG%#Cy<Jx`M!*9CYkV;l15j1v+KP4f0g~Ecq;#U**`aS+O!(p-|Erf`>^s#jUOpHC(k)Aim%-wZ^!6SpVA
{dOfJ8NRLHuTPDVymGe)bzxV;(&Z>x$*mk-7<<m8Kq>-yYOC))Sb8|YvSE~3;}gs1mL$PyGb<9%c-macHEk^V?g)|a@E^z!kIlCdx1n6VV2<5vN5>Q5{@0k?
ZKC+p|1^?Rt#ejibnyBcMjx~X{YKb(KkN%aYIJn*ZEIc*A6^cq9RPr-pe-l2m2Zl#{j3#HocP1~3D$Q=*dsMbrW)@O7z&&YUS6a7XE(pwm}Hb?PEdFk{$-i?
UTNP_qssPu1(I^4z-DXtU23s{!+g>}*ZyXWfGK~-&BH4NsqXzcR!s!3D%(z)oLtA7@VqbJzepZ{IcKNyi$maCOdm`+*Fyk7OuMLrTTu8AH-ps-eMJlRt2$7M
8t_2(F5k#PQIn}zW%;EGe=yy<>YS+|bQ2o@z3J6(H|y9m|?WhC1A*8;~?#ElUg%2dn$JhMU_eKS%#2MZw6-aO?_ccBW)s{vH0v^~hjgSe-jKYv$uM%8AQm7G
x6J%*)Y0m!9F$q2YVE`w7#UbiO9uym0cQ<@ST?`$wr5g0@lMxXah9zJi1^rz?yru9du3tn3L5%x9z<lpYS;wdEImUYfvcfR2OLl-}MQn>ejV4!>XyW6x)0W0
DsHT#U(?imY#I>m9%ea;9-_6O?zlFiq}{%;fq#3kT_QhB$*<{TX~AI;1`m$+nIjoKSwidUNO;o7?v-7ABxK&gxBO6@&a@_^=K?tkz<i~dGt%{`Ac(du)4Ww%
duXF2EF;k3tHgz$b>F`Y}?YxBiMF((_(-~c%5Jq$wCEGa>z52}5Fw>5sKSv=YPvk$neD&W(5UhilXY`|Lt-T1YBgKEN^wQye#j+_07Du7hneG+?mejfC{S~d
#}apQnxr^wd6M2AEgeL1qF*>2FOmFfNsX581J$hyZ)T32#Et|n(c0Dk3+@$PQp4?~%lKN0Ly8t&!GlZX$N+#CB!Z3mt*zPnxSD5bsle6Ve={vKY2Xjlh}B_>
oqE$<ed-sgr<Ewt`{gl`}24%i>V3<~r0(aUia2CyY~*11(=r)C=WN~aFrfT8yYeeA@mTV%zL;T6;|gpMtUd&gq0rO*&7&i}WJM!gLXEibH>^8KvMRtnNU)7$
RFUxKZiSs#j*+TY~|tz7;!nFKT|?M?JQDNcgVjLBu$TLrEZ!oIg~`u+ws8iM^NPUGyGaU$9VKzwM7gJR{a-AH;KH4n$~4IZ@`2S(N|=p?3f7Twl9*DAJspdc
!2gbcCT(%F>H!{j%OZt;%XTvC<Fbgu#)S*W4MV}q*xrl0&=fiqh@F&cS(?geo1zH~6dEe(!9yP1AZQeB~e*5GCL7*0*YB-{D3-LOS@!5u*>?Us>_zB>NVu&V
1U-qq2lP`u)+q}GS2_NToW`1N_;CuaG1jQ#U8Iqa*?=l4!S_K_e>g54p71nupH>nVPvoqh$^tL?B9K9VI;pMBz#sVIv=cPFRP?as5acp;_p%_AGOZUJ;ZT#A
u;s!7VM0#px;?F@+X_+qno22pIeRFwys!lz(gxTx`)OPav-Svby$O6A`*!9!moRbx)e1bY3N<YdSc&0%WB_@i8x08d_*SD<tLeH2?nZsqGC{t&5r)#v<f4wk
nwaPdFAOTT0r<uN0F%F%`EWevn0uQe6u&ZG2O+47#qcl%}m9QPzm{5@LP?$)P}8FbkZdKZx8T8_6)x@u26^l8{zEsskL*X7b@u1uTQX3b0+>3wi{MGy3rMy^
|J4U@%TXk&C1JJzQdGIH;R6a@D%X*X)-yh4;_87*z!YopVCeWSyW;Z3np<6={0;l6eh;$g4(C(eS>Z+-~!B(&EvJG#g*e9Zu8m#tnf3L+i9lRyCAY$_AQhGh
hc1^D8&qVISn(D!Ytyh3aL7mUB!`B!F4E$m6kF5EWdbdfQk9B%6g|HZ=en0@}=80AMnZqt`Sp065e;9J(Ozlnz8oxaf|6;PjVC%Y-_fB_UOf$)mOVu29%uZ?
OJ;}8$f!b<ypB6C00|5^h-*{!5RMII8pr#ikK(4XGmd%VD+@YaT8Yn=R@+@Zh8`wUY^>Kq0gTxazNwZ`W7S}qf#-k*Gwcu_x<^CH;yv0-OQWB6ZJ`u+!`pT!
>*M)6`-9+(WisSdgbzrL~B?PeCQ%`j7{C*z66*w_E2=(pp#9}^_F5??(nfCDZ)%D?`@c<i6}V*iEt9~p&sKXd(35nvufzhs?lscV$DH*9TK{rq1Uc|Z6krW=
ZXV~Rs(fSIrAkUzyhE7dI{K4z7kS7{DKnd)gKu;DK!Cj3r@ol18J-=Uc2qPFxoFVva5x~j~@Ynj&~SR9QW`TnVWpZYbcGlNI3wJ-qt_R2t46pqe3U;xx@_T*
!N63uQ2V-SApJY<jcB!IC>ssSSUwt-4V3_oBa{zh+qAfARNo=UpR$#_sN>e@zpa6ilK`q}NycF^7OH}q|<<@5;kJ`?H-rlk<te=BiAO`FFPd8jcREA3SJ&0#
eqT)wLeDlhEiOFdps<;7fQOy>)Qy#08Oy25&^_ey5vxr(McFdgQ8-lWss-Lj)QgDe(mE-zTINa;KLX<lD0ie_KJsc#f-#KW06Z_an83r@TB2Df^2o7OWrQOe
*&_A5Jgz00qf7Q^xVT75QtJk#xnV%+9vk=yl)&9{GTMdz^(_Bh+(u50<_k3ddO7w(f`cb~^2dJ@lw)iDt4UE!HN??}r5+1Y#-vr5DIU4>3Bo}a**H4{g=(LO
W5L$0I!@EDiJOYEA*K_8F2&uKhgdH7h`jaTCZ(d}lBCf(Kz7Jnq(X(=>}^FZ7dK9`qA#)IXlss|BF(?UrZ_sE(HvGp)u9n#*6-|;Ze>KKgzS1%clm<Hi?(?{
;F9B}uW^}7``mDj3P{=sJd@)m>1AhQSAVqXQi_5>=HfxSN3h?M{Gjs0}y4vwYdL}IPV9fpwQ>h})F0@;<ivk`+mffP)(z0OoF&8JJVZ{+@BoQ_SoxM^Q`Vkf
p*AZcwb(@|k8k1K3JuGWpujrf^X<B-<H*+j)M23@|AB?tMVOLf}!BK)x^wF|009!$kiwiD9ZuuXOD-yNjs)Z$rY;(TATE@0ow&ZX$0H<r$C6&g;M`wTew!en
29w&nB`SE`v;G9n%y@Dn_H_X`KS6>I#i`9y%*I{lPDn!s)R9CtviNLZ7gqIY&1;2?)iSzEu_x&5P6PFZkc*u||v_6DzrZGa?EqH7SU_MalzIyH!*00ZK5sm;
)~GlDC%(x#qFYZvK8Kk3pQJ%UGsR7v1uo{V;9=lbRM{+wk6Yu!2@(+)xA>pSNH2N{7LO^fx`RoUK_Y4?c^r;I$FKwb3*aR<R+;GR{hUev%L=*!nd;qZ~CH>S
42st>E^s~CcesBna7H;1Vd-l4!+rEk0l7>WCKir^^6y+176TfM+Z-|CO*RplSpbv~=hqZsd_rLkcy8(P|}UaUu&>cwaMLf3t7&8|jX*(O|XT`hJ1xb@H$XMI
CiHFwo*%p7K2tkh1ykj-&C7%{JsW19t~>poX&MVL09L#62zW#ow@1)^{D;)<)w#pg{Uhz3qH^vq3ulkYBUIKB27l-qNIya&C2C5sg&IZb-5T3nN4i`(h@=dJ
aEa=%W^Ta9Y-gprZRGO?7d@a92cu2`1N*>EWXx^>51n{+HzsANgKjfYdE*Ld55Ck$JoFA(BQ`!LN3Q6@P3_Y#yHS~-M`)!XJT)3C!!vXJ`)gx1ih|Nb3V$EW
<HIJg>*I&Ny^O{=%R(aCn*E*ZvsvL%pf1YLsjq&mLs7Hjx6jzuI%D_pVMXsMe4sUJ|Y#NCcr&x!R{935?Qt=?@m2=e)qzkgA3Z5q)Jizz(0-fNf%PC&fF-<D
KQ(pSYx=NJqq*zoTAa;JZKZf4yZ_Qd>kG~Q^2eiDyEavdP`=YS6|>9&O7{horkXubLwpL_66-ijV|L+V;|D=9aBxQ6$9x7T=X$-3AL2#nKNRquq2^Y{J(l50
i!_=WpsepX%f{i;4rwezf&iw#XlMOS;rKW&>@(%MH8!~iR!){?9b9(jCNhS_eH_e9go|ElD_wEga%Y7x)pq*!t-up8*{Cs%M~CPGb~l$mtT>p{L=^}EkyuU}
|-$C+#IwGPs5UN-}68t7TJ6umR9&Uj8U2cuzOA#`?F<n-pxPw={T)D~EN%@m$%aJW<lwvFu5E|OMeH<!ffxx+$z-8;_9Z#y5~c4k6YmnF+|?!6NyG}nbT?Va
hGx$9CIeRh&#-44^@sI=W(Pxuic7usvwC_o58sC(JrrY-g@<C-<_OxADLYwWnN5ljl#yLSb>gCO7fa}KPb7gF%~;DxpLvMW~k+t~Z7>2ciDx31bG>BVbO{3e
HD-+c8~aii#-3})LtNzXD;Ufl>sI&gS#@2eSz)xX7O3Bk)J7MXm3)eCA1<$>>{`MykwR+AmFD){cKH67KlX^a$KMI?P5k1OcI0*Aus-O7Fz9!)haf0nMbg5T
94OTJ8=D5=)*((>|Jek^Wl9cO7X2q(+Gk56BCa>3hqyfg-R)sBJ+HXpw+YWQ3tLP?s`JpP{56O%NK%o}r3dXhP?(qNj4K3Q$Ht^Q{z+WVy(Ye*?X=~+snB#x
&?zJCo~JP`JxQ8xa4wxev)iNM@{6yI?GKVA3HsMXw_AO6@tKYx1-^J%o~F$W$xmd51?;ah{D{DQ3B4Y*eQ`jx!Xpos!c%&vY8rLDHVGF{)uq@QImeQ^3z3>%
w(Dxd$vcNuOsmut0rMB##AOnK>eY4Y+J=$!Vpvm5D4tA5>|$}POHRA-Ov_U?6uC49RC$#Z?t-rb}2W)e0Rf91Ox)~drIfzXADGrC6|xxAg)c)f%ofAV9jKgZ
eRH7>fC>)5*DT<+T+Y}Qvp#soxl6E}XH?l7$Lh`2JM{istI7mg&@hO{hFLA)lmo3FvzNUOUoew-E$!AFs3u(Fa3Vb-c%g&E(^{mF%y{JFOm%61Wzytvc8mfI
`n34+_kJd4sPxmI>CwymdJusht`uxfT`LVAY#cKCS?H{5r!f8VT66Mo%-xbm5o1|!t!KH3Ra7^n+m2aaa79EU*2mF-cDT8zP&{HT!AdYOQ_G8WHjbN@JNHiS
OYTQ@8ji{vZ*XgRh2gwXyKozd*L_Vk<^vXbWa9A9g#j>XUKN#Q-OH;ck8WE5-YF4s$Y{^G9VG~Pe|2F{jGt$%M2>mxcilSxI$w9usi<MA3}$z|Ge<J5R>)9d
5^tJ~^&R7Ha5`}_+QG$0|-VMGn$2MU6sAc6|Xq9`f~$d{mu=x@Kq*@wF~yKmK<J|{UzC4H*93S`Ui-JYB-jm?xQdHc$HKKRS@TPsyAlygr57<Py<UlVoD9;8
IIgd}5uh(d#dtM|SU3_M0<eJ6Mwe4B_aw;aJW%w!z(9A%U3P+4&L4Ctbd>-u%e+iAjObk+tw`|o`7J>~Ioa5tnW`%bDL!gL2;BYU-xqK6+#{X5EE!-|mTQU;
2Z3b~Xp_Ux`(mb=$LpAW12_pMyM(M7A~O7PYzJNdfY2@Xd1IrQD#RwuQ0-^R3h8dd1-EKfK%>k4p?)!4MB+T5|E$P@BPWrxFkgJgQ<<y^K83T&nto?^T4zA8
S8q}Ob0<|=b&u&bG(6}O6H+e^5<fo3fY?;xUIV&4BuL@SItN@G_l<osz(hZUJf<7UC|jj2F2+lA*PMX{l3=u1+0^mTT1>OrYy-?(@rzBB{A4p(7DVXA%=Ur<
|`rm=RQbrXDkr1tS9=3fru?MI_A0|i$~E^>-dHPQO#x^dC#^%l}DXt{DqnJ6rWducbest;I{=AFpt(%F%;rflj?f#~u;Z{X(0mv##RCvFih3enWFgH3YEPzT
AQpS}(6`M_;v{KPG9ramE0T!zuaN%D*vJF2+BaD<=f!;(y@pFq7RUkQ0Is>RsS>P#)0Izv=(RXTU}ky?R^<U>?`_Wm8c>&D;DmZ`unnG!t-D!$J-<nd%K$vd
9%=%L;|Ln$*KJ#&3>gRV2Z51W5PX)n1`DaBs_kZ{fYo3y%%t+yUQD09)+t#y(gx-|(AAQ7x-JY`}sHC$b$7%>Qm?j&6cnjhW&;RG(u&yucRFkV@K(n9KoaPf
Zpt`ktF^$=tfSje|Q@b*<N_NJ{^PbXyNLa(Av5Nw<F(i51va<c#~+lcUA(Eo!~Q!37jf56^)euJ_Wi)ziBmo|4wOnV>?2z#@i=`{CE4pDR21BsYxy@XzkBtl
ABiNo7aW5x7CW3=prXe5IJD$I{8x<0mut!3dA?BKcY_XDgvIy4}FNBUhRUEF+3J9CEpWe*eTdw!U4&2}e3sZmcQN456qYxO+e7GKEV8W1|8`IWXa00ub!@^p
@1)F)eJj~#G+y&B1{>g(P$^YH_Ye&!q3OS46@nSYP!cc?kZsxy_eZOSn@@2`))KOP^y0BMS)zy
""",
"rok_z_ai_statystyki.py": """
z:c-pl*+j88-mGAQv9rz&wX$X?iR%&<baf*@XEMwhDlGj-?EU*V?4#B|y2re99EbW6TseFUWpW&xX>CNJQ?K!8rfo=dZq#Up8;sA|4r%!jEdtW~L&3;wn`|~
K-7s)lt>hdy89*!KxdA<Jmrz@7HOSWN0CsP)uOCBeJ6(uk0qO6w@%W@vn@cB{9t5C2<Dg24(=Z!ZSy;|mVR<dAImz=HZoA)389&D0GG??Oa5wV1`WxC3$Qsf
)Ks$e6EGKrQP5XBL|vVyM!<BMD@pxx01QO$Fn)JWQtmFZF>^@J6oxDpc<CK2PyvR)?w%kl_+Hatkz92#7t;U)q|P505sWR&nL2@r{^0-9SzqKJS}z_p3Q&EH
sA16UFvK@$Gs4-+D7{_zLElwOHt`SVX}HlB+O^k%bmC!-Y%K@3f=>vekbo+EU^^UcQ}0Di(mSO-^vWpT7bz=%~hAL<fDb{WO7U}Hp5%eRQF(>O_87|s`Yz2;
?--u(FSAJfsH$G#JJ%8Ez?k;l|n<LE}KEX~Ub8o2qu!$d4n2IN#X?<-k3T|<#Kdf>5VP<xqX5!Nkpar0vk!JuwdK-7d~X)FTlKTuEIGWzPVZ=q{2OMvp@-(i
H}Wh#fHo{Sh{vI8^-5sR4FA8+(fHoW0kRA9?V6hLDzuQ(o&Sh01n<Qte^cw*;!dudgkd+ZM|xax(4d9_5yKfQYX3<l=rfAgPz3SpS1qdk)qr|kTH_Pu}#_KE
nQEcWl++rQ^s6=@Qmv++6-c>!#9&Wj=f#!dh`w6hXL!56}-@b5WxsVSmPoln>tnRpek^D<3izbeG}=duGxbWzQrZUU{H1A`K~aYiLL-&wj!g9LdyxP*z_lLD
it#m9YM<|0ZHA~sLs7<#>@h(7feo44MkD9_GWn)8hT#q;1Yx)!0|fS&{9<4p*hCy)itNm%?Ktz<ueB{_8Z3b-8x8@`r2_GKN_b11BGgh)#9hF~OTuV_qEJN`
<P{Ct?%+4)741SQrAc#H#g9#ln{u6!CdT^6VC<QJDBR%OWW-+)vEk(eS!X~o2z9liYS`0;lqNBc#PM;Qz;r~!ZD^T=-%lb6+OZ?6_SXAce@{EiXdu-8vtG?i
&EQOk`k@^r;~|DuAP3g1`a16-fLa3JBuXr#;XMaJ_&==T7oMg+2sDhhci$_N!!!NO9PF5-0FJa3{*KNAt^Ic;#{O#?+;Ncze;i;{(=?F4ispQC=Er!vh)qcX
3jjD5yl&^WP&-r>L9pEBT+5EybE&EqI7L7q{2C%_OPXn`vlSi&EG2F~Sd>P83@dg0RpU<MjMq@qQV0)gU9AVA+7(+@yV+ra0G6`!&s1%%fkC;SqA#-62#7>y
o1fA;$2(WBQ;;0#Qhe|_kT9zQ$rU;p<XpTqAF)H`*u6!aP}6Tf*cmd=DZYv{6ky7@6rLyk|uX3g_bmS&*9)nk#)VIJ{G;t(-+&PGp9j$fS|Jvt`z&@xz^o4;
YDxGHP>U7^eb__SQ3(o~;U{7SYZax5l@D5EFptp4YKrp+@AwFX>;e#!XFKaq|c)Te|8amaXx&x^d0Mh8e7J$iEV&EsSL`0>eW|Mm0dPhJ7B-#f=)RASX{^Qa
W~@U)7{NS8i?NuH<alHT9JXg@ywGXcYZzBrZ`EP<rnbOe&9>IfttdvWyo(SQ11ojf`AU*f>!!b7%+VlmF0zud$B*!cI;Z!(mDw?|?4_AzLRQn>6Zs55n3Mb4
|QPo6v(Lg4{4X|lIcXTOy?)ZHh`QS6UTkM_Rfdz*v3|M0!(-r0S3pK$%fTZM%E>C>ZUkNsyyPlqV{0v=bu`+Eua6JPHCzK`vTeX9zf{EU4&uR`fNNPCFN%`h
<&hW0QQWO&gO5~*MpJUxAX_~zuv>yu}`qK>A3SjFLCxEDq_j<)P5J>_L|!2|g+FW2-_Eohoz&}Z}jeS#|TF}a8q>Iqe};zM{Xs6v<qAS?JJE-pZ<>FG_Relt
~a!Da0WA;LKih%aI4Gx`N~B5I;gXzWoUF+>T7ZXE9|qVlqu@9`{?yt9ZB^#FR8<R+jmE3ry*DPL$t@Bu1-@3#js7&quMk*^|Y!boCbp2*)yA(l__W4?#8rpG
VKqigW(_6kv!pfRcJuT|8HOAai_3$X{vUC>9+deutEr*)K&7#6?-^Yjfp66?_uD5=VLilc<UN?zdjNc1IAp70pkuc*uArI6^$G)xJ+$`&~fsf?^FK3qpDK=E
z_Cdz;D^7yNhKa;SIo&9o^?PHC7>RBn;f@_}dU!-ve9*kYX`rwYfeg5+6*DsHc{ijDSzdnAc@OtYsUxL#o6tMP_jAC~*0twjr7yq@s03VG)aly!h`eiY`=5Y
nuVed<@lwM;v-;$+}Mj!0+cL~R!VF_UbFDh_AfT=15E_+HPDwe357=n9f)Dbwk07F!=s30y)0wEiOc%aN(@SW%@6-^u6oeT7Lq^-htw5rX=5=PFT)I-Y|6)A
|-ikA|(mkZ!lXv+BxNA>=}!Svw3ab3cpZ03Jq#p66r^X=^d?WI>jtZ|V-2aFNXbd*g?vepa;L!vfN)2qrrwy4mS9>}-)IL2AUX-G40^H61sGhSX!X;h}VaV+
vg5*BNa?6Ctrr{nghMNh^<G=u>q2xVO)pu<7*W=>UJ?EO2IU|)-wqbPRVZLNT(U^W9ar1Q`lfuSKY$_VP0Q>L(3@OK24LkpHU_tCfWQArf-08dx~8a5UM#I0
2pi&HA|JnxLeKznniVHA{SjR<_Jf)osQAZ)^zg?x6wg3I*dKiHKBMMCa8L{u1HoU2wKz=4Q%4l&6^6vOm3qG7T1#U=2Q%?%d6K7TdHta=gwyf;5a4V+r2V{o
t8Hnk6;h~vbf#Hwhpf$9%9<snHe1c&1U>k}Lzpf^>`?c>0IXd$Dd61|T-iuAv9eg#8=6Y0e%4~sE2=k}`Zkn20O4;?g=6f`<v$N*cqQG*K`B59*e`(rgx6L$
RkEA`aU<PJ%X;@1Q<SR8GHucG8}uns3sr%2;#;e&ObGVm&6Vp3q)u8#gXu7ZtD4^%8n(OH7{mb|5L5-q}-9HcVm7f=G<W%9t?p{t1kQ&U5M2jB8iX^Z^<jnp
UuWMY^)gvkL(lu>;|1;4sQVs&;Oi(C`6X@qyQfoun1!cyeOdtEDQsj;>isRC;z6se>Oi!6@Hv8+8|hwkaYnI_iJQNCfI`v_smN*mb_9HBluYic+xPb+F1g4x
qBQwN4=jK~2Dsfj@~;;YNPWQR<|g`lQ^Ubj15h*5XK<fyjEJe><gbW^y#1g~9vLaCQeznS4=+2aRj)54Rc<PF49#aO>yr4cA_1OyH4L7QNR`!c1;#CrC`D7r
K{@YOLckQgmXL6nb1;6W7ydyQF?Lbij#<@@L@`~J8P@dZhctt+wEgJ8UXAQM_U=zOTRd<b}ODf~3V?CQ3!lwzZg4K)yS5Frz$nw%YA;-+~t(YEh|Xm)TL_4j
AM>2JmW7A56amx7oaxbASbIuP}C2&=y~nDuEptQ?IYQ29kcwnJ6;sD|5l!?&I~_}-5DRi~Y)H8P##fa+&csUE6i_Da_@%Lc1cPwd)MG*~(38?hQf4Z?m40t>
X6{?6QfBI0+A2)#<HJP@xS%qkiibEFmk(A%M$b{kf(vAO=h<9RAGs?xlCnjlj46J<t<@z@>u?9Xd|1=bv#IwJ+>J;J;ysQKAYX%~~u(c&1Q0K?y26`e)iQHS
E_;$NVn$@&z1EkfU-a98`_SPEZ+Q8@rEW9NT?Hl4HI(Z0Br1B6+$QzJM#!_3}U2OXv7dt_3vpFu1KK1wNUeOXj1Fvs<$DFL}ArNu+?jHlI!+szc>!WGm-lWK
9sU`3xeB3=9DB7z02nWhV#hFQ9%6sS*3Q<+e57`q@c*AMj?J*fB%eu~n^yi1ylUAL#+)@h8(06xknw%87ZX0{H9ToLneD$=#C-SSp<Bxs$?qD%7HZn~6%TAL
l$EY_<_Oo0ikh8!x|UajRI3!p9Tf<hR#hVabCjBnzv5euieg!<O35L1s`ugx{M==B&?qz8uT%vPtrLiWZ`tuk0pa_h@{(Kt`jQpL8o-ZDkAx-E3*>2-2ejnc
7eMg!XMiVASOsG+_$UX;=ok1#w04Uy)h2*<eI;^80L7eo}`3f{Yixf!*d=D0|0P~}B*EoQItN+|E)GbY2DR&Ll>F9Jps9sRWem-i%;YJn%>bFxjmfw=i6J9=
@#=JlE@jAZdRR9Q3N*JZ`z`Xfv`1S2Vd*DG8R$JIr>Bny*GtF)Mg=HQiXYPQ}a*g_Ijp7KMB3^WGj6;LEF$NWwXFo}g<2$A%asE(><Z2ViNSpao@3xo4THxs
S{9*PezP{#o`Y-g#oE4WvOZR7(jS98P<(@=;EW35I%VMrm1T^+}mApuIIUvf~L051`Z%#1;ZKtqX^$(A%gS!bBP^A^y52iLM3JCY|0*5oF2JuoFODyz(K-EP
zY04ni;u47qvwB86I3dzCfPT@bILAqv`3l_Q42U``3mTbj;GLltO+-(EK761TDf~X?L?W7r?f=V;A%A=nd5pQT%3`;tkv{0=~j4a|HE{|uKNJ3qIAeRzvL5v
1|CuaDAnCEKZXe|UBN0+!|j@+Vf4dU3*x49lCj6>%p|IoZqOZ|>utM~~UCIW|Pr`#28aDi%_1uU?CNeH%bOlUB5;cOWItuql1rBMLa@aofaXXlrqMqyRVru>
kT5LG1Nc1O1i8p5mgO~rHTfE$%P3{U}&dpl66jQ%Ooc4ljyy9ga76I!izM}Zv{$1eI#E~}NbyS9Q}mMO(@xvbZYss|nUqNpJr0oOP9@~&M`v)!~2g;KAm&Q(
=JGp}A7bJx{`w1#EUS}7IP(>K;<OZjwE8Q5c5y;Vky;Cehk>7-zIZJ<T+y;EX53@)TzbDYXiYgXT;(E5aFZbzrG&;Hw(5v>_OC_9IG23#F2KT+{23Po_qqXf
oGukyAH&?};UH$c1U`YCk#jK(79<;*WA5e%{hO(j`X%AGq!yQpdusDNMa(6{UE5Hkf702FN(umA@*`I;lk(x6fYi9Yuh!vR1OHYT6(B2IbfZc%YC0H<og&Q1
w44hv>-%r9-b6L#Rr6c4n};n>gE3mFLj2DwhkDEnK{CPHxYv}=y}W7^bJp$5dwa{T5)ShFk*6&yHi=RtVx4JiQ2iRt&M>*Jv7Iamq4^%L}phk!uoz&7so;D9
64@VKJmra~Z6z4+qxSPk6KV2P|Y;8wur)3f1K8(Rw!5-s)`sbx-4BkS#S&ZjQoM7YVwz^T<4YL1Ed0nJ5MiD|PCkwC$qG^vkIqr!ls;RJ;4)=Dz#GHAERl+X
H9kG7fp*5tSQg|^PPk+d0XT_Z)q@(OM2mdPOdi#Eg@cGMEuL3NcXB^<*h-Bt%wQ?2`;yG8HY9f%zc3qiW0U)fvvWKX5_Qs~EUQ&6tRfF*{dqfG=52DemHQu{
Y5Ze($h%q#&Rl`;B_j-D`8Y}<pa_Dt2@W-MBKJ1v9TC$UMGo>Eu9B%gWoPUBHjE1+L@-2#{C4IMQ!!0yQQ0#21}@8}^wAoEqHW}S|!s4<`^KbsD?7^li`4=6
dDT^-NTG?>*}A}OemjVLdpPpHoNwP>2U)>>0h{z`cr%#h2Bj!%nyK85scK8Mm8lvafoMKA86ZK6SBV03%P1JUHmJ#3wQ$fmb2=Y_ebX5?i6mo=|;`Um0M{>A
~QQHnf~MCg=Go87^UE5=)AgGsZ_UzIw1+>$xM)^+AcHMuQsq~}RyqA=S6=v}=vq{*J)kpI6V&vYuRH>*0WrFU(Ety441*%<dyO|)lh><bsPtv`vDkpwRio)w
pA*=Cx|JU;Z0S8+*cSqj)COf~nnFL&HMMP=+>$0QXL7<<!YiMb=4O62C%-`<+Q+O`{stk8~KNILOltRM7DYR_93&XyVTGPBb$IvlhL|6h_|#@CG3xap-A$aO
#O3gnFRmNhed5d@!HJKbhYma0P{YueDwN?iFPkKAJ~;71;+-~;HI^$|M%!r{FXE6SsO{DC3rkSBF;$#Oi>6L7te_lo@dd4z|NR<$?e8X5BhEP)=xZ~(g7Q8X
tzvpv?#a%cRe*vybNc=Dh{P>?ckZi~49#!P87DOuW20w1?HdxjKyavOoB&%JxxlHEOSxh)}U4As^&tr7oFUuDi#&zUNciQCz>#O>X}q`RbeEqyhR>Q!Q%Sve
o<COzJ*xlc=DXQ%_(CI>WvK|VQSK7@dd+>#?<XUtN}1CbzZVr`im-nPUscDRTYcW#8+9tx&tL=ax}s(Y^KPVJZIlQh9<o9zEoLDvTJ)DU?k&1c%N9ha@~9S?
^|Nr@B<dHHhV%H(!1^4hyT{ii|uYdm)HOHp*fkZo|T`{|;kLnt4}TbcYxd3E~~%wV$O6IXL~&Us*Jb#y@dj%sgm6Vg^IDNXYb&kk(SVZpDRn+SekZX)MvQ=B
Q>A0im*?UWe{5ziNuJjHPr;RMiKYfTa}ZQKp3RaRhq*Py8}0OYi&J*Wfum(0w)$R(KmLJvBUAQ3*yWq^Apac_ZjR;pRZK`I7&XXChI-o^$RUP)`xIG||aTGn
)aabAcbKFawtQl$@bS$!OCKqYHhHMlcL^9vF*pOl>0otP<zI#k`%y4K+yY8NX#BkRn}aF2?>xq;?qF<;F?&LHd=7pDhjfb;ahnZW~}u_rRTvd-d8<;nL|txi
_sntz@`yay_dhb&A>@LVxsOV<K?+hq~0s@23mx&|jVAZHiP;{&+JVm$ec%8fSS$^F=?bn)@;c%q=b`A~oS2PR?+mp2o9i4%4(Ve0>uZVmz8HA=`=93;q!Neo
j4(Qz|;_O!ugaPDXF6vS9<$PCyX%j9}3IH(zdZlY`qSSCbF*LRWhwI~qi?%<^JEiJEin&asLBJi%ub)W>*PT5fJm?b+oQ3(@5HtMO_CV8i~;x-#oGZ+bp&uw
?-0<K-lHP+5un;5x$*C5OtCZ<i(m4%U?LwfF0SMHm=>*BC;b!9QUS~-|RQ&~Ft8Cc0}xXoH40gUoPFKJgOQ)%WMZqMBnU3-YeVHnN|gEZK$oS<uNyr8^MoF)
r!;eD`qz{=y0*Pv7MIdHx4@vO5$5gZDUi_lh22&zP3E>8;}&(Yp7`l~uqB|a^Rp%u)<wV8c@Z_O@B%0loOhg-E~=Ts218*w2CDC+PH_qNpqTByU$`4niw;)D
KVK$VF_=ivlNu@bw0<xA=&C|?^|_ua-q7>v^pvgaCWZ?~rtCb+jzHPA|@lZLwZ@T|LUPZbaC*>l2F!#x;=d(eY>r!tFpR>Q{=tm(QKZ`~F<VGEx5D^Ou2?iK
_0yu&k&<2+x|J~NJn2yI8c<}AE<U)_8tHXIDc%?EaFU^xdvbMrU6sU=+|Y4=EvqNKND)=_t{Kz|Rs16;F)R`CT->hr5Gt~SL6^ckS^t*Y;aSzGOuq>n(HJgS
LZCgnR;w9X8=WnBsmyS3#fC3C|c)krhVqnZh0P7sPdeSn7yqah@xhto4lP)ZO80{s%H?<DPr#QO^Oo@~mh(Nc;gM7>R{`nGD*)b~`a?naAWb*LQeCgsi~^o6
LM-aM_)bYLT%jM@tU7B>W!i|w<AzdJa<qf4foNv2WVF+OZ(A=!o^@YYtebd@Q15^|UN;D&bW=^P|;Mk;h_N`MC2dXS73sO9bna${tD?Q2?&<nkIk$>lYuj|t
m@--EMGZjZ_)Qm#o+9N5be-#d6qMp^{837RODTTJjw7rja-B582TIMAubWL`ya=;s1&5f~fm7jkFt)Lff@LV3rHRd$OiQhS?c3ZdTXd|%>HuX3k884>n<skT
bD@+K=uouR#(Er$<E>GE`8T@AYyVu_Y(8?^e~Z@s~A37y{xP9Fy$wTiNiq)?QS)AI3Hj*l8+*FGo?b(D8Evh<1Ep3odnVr6p-2_CI;M$J39k+OB^u(ea8-u2
YTS7Ujnt*PF1P5G*D!sz?W0UTAo<C!*qopJ+%Vuqnn4vi@$7m=Kyjy@kSq!z1gQ)3t!<ajT~l<8Y;426`ZOZb3NVic}xa6d(kJG;^Fo0khD>3Zy1=k^VMfbz
MS2xgAbT;`g-gFfN~_ho>H>JbXYx8Rny2$)zhb=?@L3g?x12^-zQK-Vq=mv|oo-3W#kboDL~(^sMycZbQsbzRgq@0XG1m}8_)m2EptqZs!N2Wd33>7z8jHdH
Km?w200(O8=!Ha6N%J$W;H=muO$U)^A*>JgK6YBlza`*_P8&hkKr;O;zgqK=wS#jdkSLNwr^$`0WTC_rX|1+3PmW1(Bo=mIF5@_YBR5yvm&bo$FQ0Vak@WWq
`OkPQr3eAgcq^D;l5F7x97@lH0@%3{L4k6`K!fpSs>(F7h)=_b_*Z(tB(eLs}@&b_4td3s0R5!g1QtbtrY7`K?s%dK2@H+HVv76UC>iCfM!DK6FPRqU<OnA?
sz*{8gI@d2+!U$@!gMpfVO)R#hGrXdxITaJSHboU_F2fN6oxVsOH-Qm2LVjj`cNcc~4$mt5)+rzV=Dg)x&S}4jauO?d;P6oAxX5d?a8<lAq)m>2U29v!c6*&
jJGKS##@Sz<<7{X^fI&v0i`$;>e`W&TcVQ6Zxic+8b8r7OFkhf0liFr-Ev#)vtM+QxgAnQW@3T4iyY@)KBERrX%<afNx(7fkyBDeQi=eLlrQiz7ZGI`xA-ZT
}`vDG=++S)y{NLg?7@pCIxhxbDcEX+;X4qahbMTRsAF56D&n_$q`Rx5NNBGIGqkLHD^Q%vwe_m-fs)Fr7Ynd@|388<eP6`pL1{ImS$pB7fcKT-Ev!UsSYi^a
`*zH{JSp`8Uae)Aq71bGYTy8fIta{xK5<z;D+&Xd&B8@5$ud`^wsd?5cr?!?AxZ}N1WlDU>HM*E?xSJD}RZzeToc8sSO7d$(#%eX{=ayr&GiTT}Yk{rkR6P@
>?hzf6I1&*p<=GSy>ti_#pnFU@=TLPD?@HRQTD^B&Bjl*<R-~1S3O8()&mRox09v!-p$RenJEs=|tHg@mPq0N=%T{h#3OSL%{ua!%x>;-rcY4{j=>{z$|w71
H%cgalHQCa5E94v76ZW-kkKRhs<WZ8Oe<3HZT)ds2nBBx=+!71VS;#$Vi7!yJ**#sqa^fjE`ky<l+fp6gA3V9_cOx^4*w-*oGTFl1QZNo4Zu4)(KC0{R6jva
Zss57BkF=rI^s?BdRym53Zl;kmW@1KTf?=Q)C65>I?vD3e~R<8>WVWrzz?uL|<?sin*T<t06YOr??54M6PDP9D)r#AHfG!Nul6nI^yU*?tAa^M8-8k{+JE3m
vIx;<fm;@d<Ic-&&iL7n0iaCo81j_HvX4@$(eQ%vbiE^iH%;flBdkqWLNc^?sr(3!*Iw_*uKuR)$KFf4>N<hB}oC;rrdAa$2^JJA)fg@^g3sPxqrswL;L4NL
X$X{xUj56s_0BA_r)W0uX(yqWN{fmDLiM$etlGD(9c3e231QQJx(C_F<kuhfi9c-~c()~4C+#X0(&&kOwR_MOg1Y2`*6b{*HG{?zg;&Q2*z2rfZ`lI>Hc@G&
DVPfRJobSlnDBAE(H;+C#Pvm?j0Sf-{}a@vrH8O_FYA!CwZilmwc52UMAds?2^TM3+(psL8!XX564qL+TxB{<0whBs)@ZRthy@rMQa7L0DK1t0u#)*M$-7nZ
M?yh=c#!~3S=iWy_)wJoaz6CN<N_e;>Ipm8biR%BiTQ8c5qUR2p34B_lSb5@_`5#(*iSm|$g3$AlVV|8)q(E_79_<El?e@V1WvKE1|oOTyMB`YO^b_A~u^pW
X&pSC~vK3WyuS9>3d8qW*URa+4{{-gf`TfJ__
""",
}

CHARSET = ("abcdefghijklmnopqrstuvwxyz\u0105\u0107\u0119\u0142\u0144\u00f3\u015b\u017a\u017c"
           "ABCDEFGHIJKLMNOPQRSTUVWXYZ\u0104\u0106\u0118\u0141\u0143\u00d3\u015a\u0179\u017b"
           "0123456789 ,.:-%/()")

# ---------------------------------------------------------------- sceny
SCENE_MANIFEST = "sceny.json"
# Publiczne pliki statyczne ze scenami na stronie AI Biznes Lab (repozytorium strony, katalog
# assets/karta-roku-2026/, wydanie przez potok strony). Kopia manifestu w repozytorium ceo:
# NARZEDZIA/scripts/rok_z_ai_karta_zasoby/sceny.json (test pilnuje zgodno\u015bci skr\u00f3tu).
SCENES_BASE_URL = "https://www.aibizneslab.pl/assets/karta-roku-2026"
# Skr\u00f3t sha256 opublikowanego manifestu; ka\u017cda scena ma sw\u00f3j skr\u00f3t w manife\u015bcie.
SCENES_MANIFEST_SHA256 = "e16d9cc91c3c2b0768607bcbc673f0bc1882189ad36aa90e3ecb0ca3cfc6b459"
SCENE_CACHE = Path.home() / ".cache" / "aibl-karta-roku"

PROGRAMS = {
    # klucz: (nazwa kanoniczna, nazwa folderu skilla)
    "master": ("AI Biznes Lab - Master", "master"),
    "nextlevel": ("AI Biznes Lab - Next Level", "nextlevel"),
    "marketinglab": ("AI Marketing Lab", "marketinglab"),
    "czujka": ("Czujka firmy", "czujka"),
}
PROGRAM_ORDER = ("master", "nextlevel", "marketinglab", "czujka")
SKILL_ROOTS = (Path.home() / ".claude" / "skills", Path.home() / ".agents" / "skills",
               Path.home() / ".codex" / "skills")
URL = "aibizneslab.pl"

# ---------------------------------------------------------------- typy
# Progi tymczasowe: brief m\u00f3wi \u201eg\u00f3rne 10% uczestnik\u00f3w\u201d, a prawdziwego rozk\u0142adu jeszcze
# nie ma. Do kalibracji przez @cto na rozk\u0142adzie pierwszej edycji; do tego czasu na
# karcie nie ma linii rzadko\u015bci.
PROGI = {"budowniczy_godziny": 150.0, "architekt_edycje": 5000, "maratonczyk_seria": 10}
NOCNE_GODZINY = {21, 22, 23, 0, 1, 2}
PORANNE_GODZINY = {5, 6, 7, 8}
# Kolejno\u015b\u0107 \u201enajrzadszy pierwszy\u201d bez rozk\u0142adu: typy z najwy\u017cszym progiem wysi\u0142ku.
TYPE_ORDER = ("budowniczy", "architekt", "maratonczyk", "nocny", "poranny", "odkrywca")
TYPES = {
    "budowniczy": {"m": "Budowniczy autofirmy", "k": "Budowniczka autofirmy", "look": "A",
                   "hero": "godziny", "stats": ("dni", "seria", "godzina")},
    "architekt": {"m": "Architekt agent\u00f3w", "k": "Architektka agent\u00f3w", "look": "B",
                  "hero": "edycje", "stats": ("dni", "seria", "miesiac")},
    "maratonczyk": {"m": "Marato\u0144czyk", "k": "Maratonka", "look": "C",
                    "hero": "seria", "stats": ("dni", "godziny", "tokeny")},
    "nocny": {"m": "Nocny konstruktor", "k": "Nocna konstruktorka", "look": "A",
              "hero": "godzina", "stats": ("dni", "godziny", "seria")},
    "poranny": {"m": "Poranny strateg", "k": "Poranna strate\u017cka", "look": "B",
                "hero": "godzina", "stats": ("dni", "godziny", "seria")},
    "odkrywca": {"m": "Odkrywca", "k": "Odkrywczyni", "look": "C",
                 "hero": "dni", "stats": ("godziny", "seria", "miesiac")},
}
LOOK_LEAD_TYPE = {"A": "budowniczy", "B": "architekt", "C": "maratonczyk"}

MIESIAC_MIEJSCOWNIK = {
    "stycze\u0144": "styczniu", "luty": "lutym", "marzec": "marcu", "kwiecie\u0144": "kwietniu", "maj": "maju",
    "czerwiec": "czerwcu", "lipiec": "lipcu", "sierpie\u0144": "sierpniu", "wrzesie\u0144": "wrze\u015bniu",
    "pa\u017adziernik": "pa\u017adzierniku", "listopad": "listopadzie", "grudzie\u0144": "grudniu",
}

# ---------------------------------------------------------------- wygl\u0105d
VIOLET = (0x99, 0x59, 0xFF)
INK = (0x09, 0x08, 0x0E)
WHITE = (0xFF, 0xFF, 0xFF)
LOOKS = {
    # A: ciemne t\u0142o, budowa wie\u017cy (wz\u00f3r kierunek-A).
    "A": {"bg": (0, 0, 0), "ink": WHITE, "feather": 24, "scene_size": (1080, 640), "scene_at": (0, 140),
          "header": {"text": "M\u00d3J ROK Z AI 2026", "w": "semibold", "size": 34, "x": 105, "base": 108},
          "type": {"w": "bold", "size": 66, "x": 104, "base": 843, "max_w": 872, "color": VIOLET},
          "hero": {"w": "bold", "size": 158, "x": 102, "base": 1003, "max_w": 870},
          "label": {"w": "medium", "size": 46, "x": 104, "base": 1068},
          "stats": {"w": "medium", "size": 38, "x0": 102, "x1": 961, "base": 1146, "rows": 1},
          "rules": [(103, 1190, 962, 1193)],
          "footer": {"w": "semibold", "size": 31, "x": 104, "url_right": 961, "bases": (1239, 1278), "top": 1205},
          "badge": (842, 70, 962, 120)},
    # B: jasne t\u0142o z map\u0105 roku (wz\u00f3r kierunek-B).
    "B": {"bg": (0xF5, 0xF0, 0xFE), "ink": INK, "feather": 24, "scene_size": (1080, 375), "scene_at": (0, 245),
          "header": {"text": "M\u00f3j rok z AI 2026", "w": "semibold", "size": 34, "x": 94, "base": 111},
          "type": {"w": "bold", "size": 72, "x": 92, "base": 214, "max_w": 890, "color": INK},
          "map": {"y": 620, "cell": 15, "line": (0x3C, 0x3A, 0x46)},
          "hero": {"w": "bold", "size": 196, "x": 100, "max_w": 880},
          "label": {"w": "medium", "size": 44, "x": 100},
          "stats": {"w": "medium", "size": 42, "x0": 100, "x1": 987, "rows": 2},
          # pas mi\u0119dzy map\u0105 a kresk\u0105: liczba z podpisem tu\u017c pod ni\u0105, potem r\u00f3wne odst\u0119py
          "flow": {"top": 726, "bottom": 1154, "tight": 28},
          "rules": [(92, 1154, 987, 1158)],
          "footer": {"w": "semibold", "size": 31, "x": 92, "url_right": 987, "bases": (1211, 1250), "top": 1172},
          "badge": (843, 75, 987, 140)},
    # C: karta kolekcjonerska w podw\u00f3jnej ramce (wz\u00f3r kierunek-C).
    "C": {"bg": (0xF7, 0xF4, 0xFE), "ink": INK, "feather": 28, "scene_size": (960, 480), "scene_at": (60, 160),
          "frame": [((44, 34, 1035, 1315), 3), ((54, 44, 1025, 1305), 2)],
          "header": {"text": "M\u00f3j rok z AI 2026", "w": "semibold", "size": 34, "x": 102, "base": 132},
          "type": {"w": "bold", "size": 112, "cx": 540, "base": 752, "max_w": 840, "color": INK},
          "hero": {"w": "bold", "size": 192, "cx": 540, "base": 955, "max_w": 840},
          "label": {"w": "medium", "size": 46, "cx": 540, "base": 1030},
          "stats": {"w": "medium", "size": 38, "x0": 133, "x1": 959, "base": 1121, "rows": 1},
          "rules": [(112, 793, 965, 797), (111, 1049, 970, 1052)],
          "footer": {"w": "semibold", "size": 29, "x": 104, "url_right": 972, "bases": (1217, 1253), "top": 1152},
          "badge": (838, 90, 985, 145)},
}
FORMATS = {"4x5": (1080, 1350, 0), "9x16": (1080, 1920, 266)}  # szeroko\u015b\u0107, wysoko\u015b\u0107, przesuni\u0119cie w d\u00f3\u0142


class KartaError(ValueError):
    """B\u0142\u0119dne dane wej\u015bciowe albo brak zasobu."""


# ================================================================ liczby po polsku

def _group(n: int) -> str:
    s = str(abs(int(n)))
    parts = []
    while len(s) > 3:
        parts.insert(0, s[-3:])
        s = s[:-3]
    parts.insert(0, s)
    return ("-" if n < 0 else "") + " ".join(parts)


def plural(n: int, one: str, few: str, many: str) -> str:
    n = abs(int(n))
    if n == 1:
        return one
    if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14):
        return few
    return many


def fmt_decimal(x: float) -> str:
    x = round(float(x), 1)
    whole = int(x)
    frac = round((x - whole) * 10)
    return _group(whole) + ("," + str(frac) if frac else "")


def fmt_hours(h: float) -> str:
    h = round(float(h), 1)
    if h == int(h):
        return f"{_group(int(h))} {plural(int(h), 'godzina', 'godziny', 'godzin')}"
    return f"{fmt_decimal(h)} godziny"


def fmt_tokens(n: int) -> str:
    n = int(n)
    for limit, word in ((10 ** 9, "mld"), (10 ** 6, "mln"), (10 ** 3, "tys.")):
        if n >= limit:
            return f"{fmt_decimal(math.floor(n / limit * 10) / 10)} {word} token\u00f3w"
    word = plural(n, "token", "tokeny", "token\u00f3w")  # poza f-stringiem: Python 3.9 nie zna ucieczki w wyra\u017ceniu
    return f"{n} {word}"


def fmt_days(n: int) -> str:
    word = "dzie\u0144" if int(n) == 1 else "dni"
    return f"{_group(n)} {word}"


# ================================================================ statystyki i typ

def card_numbers(report: dict) -> dict:
    """Liczby karty z raportu licznika `rok_z_ai_statystyki_v1`."""
    if not isinstance(report, dict) or report.get("contract") != "rok_z_ai_statystyki_v1":
        raise KartaError("Plik statystyk nie pochodzi z licznika rok_z_ai_statystyki_v1.")
    r = report.get("razem") or {}
    hour = (r.get("najaktywniejsza_godzina") or {}).get("wartosc")
    if not (isinstance(hour, int) and 0 <= hour <= 23):
        hour = None
    month = (r.get("najaktywniejszy_miesiac") or {}).get("wartosc")
    streak = dict(r.get("najdluzsza_seria") or {})
    for key in ("od", "do"):
        try:
            dt.date.fromisoformat(str(streak.get(key)))
        except ValueError:
            streak[key] = None
        else:  # seria spoza roku karty jest przycinana do tego roku (mapa roku ma 365 dni)
            day = dt.date.fromisoformat(str(streak[key]))
            streak[key] = min(max(day, dt.date(YEAR, 1, 1)), dt.date(YEAR, 12, 31)).isoformat()
    return {
        "godziny": float((r.get("praca_z_ai") or {}).get("godziny") or 0.0),
        "dni": int(r.get("dni_aktywne") or 0),
        "seria": int(streak.get("dni") or 0),
        "seria_od": streak.get("od"),
        "seria_do": streak.get("do"),
        "edycje": int(r.get("edycje_plikow") or 0),
        "tokeny": int((r.get("tokeny") or {}).get("razem") or 0),
        "godzina": int(hour) if isinstance(hour, int) else None,
        "miesiac": month if month in MIESIAC_MIEJSCOWNIK else None,
        "miesiace": {k: int((v or {}).get("dni_aktywne") or 0) for k, v in (r.get("miesiace") or {}).items()},
        "dni_lista": [d for d in (report.get("dni_lista") or []) if isinstance(d, str)],
    }


def matching_types(nums: dict) -> list[str]:
    """Wszystkie typy, do kt\u00f3rych uczestnik pasuje, od najrzadszego; Odkrywca zawsze na ko\u0144cu."""
    if nums["dni"] <= 0:
        raise KartaError("Licznik nie znalaz\u0142 \u017cadnego dnia pracy z agentami AI w tym roku.")
    hits = set()
    if nums["godziny"] >= PROGI["budowniczy_godziny"]:
        hits.add("budowniczy")
    if nums["edycje"] >= PROGI["architekt_edycje"]:
        hits.add("architekt")
    if nums["seria"] >= PROGI["maratonczyk_seria"]:
        hits.add("maratonczyk")
    if nums["godzina"] in NOCNE_GODZINY:
        hits.add("nocny")
    if nums["godzina"] in PORANNE_GODZINY:
        hits.add("poranny")
    hits.add("odkrywca")
    return [t for t in TYPE_ORDER if t in hits]


def stat_text(kind: str, nums: dict) -> str | None:
    if kind == "dni":
        return f"{fmt_days(nums['dni'])} z AI"
    if kind == "seria":
        return f"{fmt_days(nums['seria'])} z rz\u0119du"
    if kind == "godziny":
        return fmt_hours(nums["godziny"]) if round(nums["godziny"], 1) > 0 else None
    if kind == "godzina":
        return f"szczyt o {nums['godzina']}:00" if nums["godzina"] is not None else None
    if kind == "miesiac":
        return f"szczyt w {MIESIAC_MIEJSCOWNIK[nums['miesiac']]}" if nums["miesiac"] else None
    if kind == "edycje":
        n = nums["edycje"]
        return f"{_group(n)} {plural(n, 'edycja', 'edycje', 'edycji')} plik\u00f3w" if n > 0 else None
    if kind == "tokeny":
        return fmt_tokens(nums["tokeny"]) if nums["tokeny"] > 0 else None
    raise KartaError(f"Nieznana statystyka: {kind}")


def hero_text(kind: str, nums: dict) -> tuple[str, str | None]:
    if kind == "godziny":
        return fmt_hours(nums["godziny"]), "pracy z agentami AI"
    if kind == "edycje":
        n = nums["edycje"]
        return f"{_group(n)} {plural(n, 'edycja', 'edycje', 'edycji')}", "plik\u00f3w z agentami AI"
    if kind == "seria":
        return fmt_days(nums["seria"]), "najd\u0142u\u017csza seria pracy z AI"
    if kind == "godzina":
        return f"{nums['godzina']}:00", "moja godzina pracy z AI"
    if kind == "dni":
        return f"{fmt_days(nums['dni'])} z AI", None
    raise KartaError(f"Nieznana liczba bohater: {kind}")


def plan_card(nums: dict, programs: tuple[str, ...], forma: str = "m", typ: str | None = None,
              wyglad: str | None = None, edycja_master: str | None = None) -> dict:
    """Co stanie na karcie: typ, wygl\u0105d, scena, wszystkie napisy. Bez rysowania."""
    if forma not in ("m", "k"):
        raise KartaError("Forma typu: m (m\u0119ska) albo k (\u017ce\u0144ska).")
    matches = matching_types(nums)
    if typ is None:
        typ = matches[0]
    elif typ not in matches:
        raise KartaError(f"Typ {typ} nie pasuje do liczb. Pasuj\u0105ce typy: {', '.join(matches)}.")
    look = wyglad or TYPES[typ]["look"]
    if look not in LOOKS:
        raise KartaError("Wygl\u0105d: A, B albo C.")
    spec = TYPES[typ]
    hero, label = hero_text(spec["hero"], nums)
    stats = [s for s in (stat_text(k, nums) for k in spec["stats"]) if s]
    scene_type = typ if look == spec["look"] else LOOK_LEAD_TYPE[look]
    return {
        "contract": CONTRACT, "rok": YEAR, "typ": typ, "typy_pasujace": matches,
        "nazwa_typu": spec[forma], "wyglad": look, "wyglady_do_wyboru": sorted(LOOKS),
        # Do pokazania uczestnikowi: nazwy pasuj\u0105cych typ\u00f3w w obu formach (identyfikator tylko do --typ).
        "typy_do_wyboru": [{"typ": t, "m": TYPES[t]["m"], "k": TYPES[t]["k"]} for t in matches],
        "liczba_bohater": hero, "podpis_liczby": label, "statystyki": stats,
        "programy": [program_label(p, edycja_master) for p in programs],
        "programy_klucze": list(programs), "scena": scene_key(scene_type, programs),
        "progi_tymczasowe": dict(PROGI),
    }


def program_label(key: str, edycja_master: str | None) -> str:
    name = PROGRAMS[key][0]
    if key == "master" and edycja_master:
        if edycja_master not in ("IV", "V", "VI", "VII"):
            raise KartaError("Edycja AI Biznes Lab - Master: IV, V, VI albo VII.")
        name = f"{name} {edycja_master}"
    return name


def scene_key(typ: str, programs) -> str:
    progs = [p for p in PROGRAM_ORDER if p in set(programs)]
    return f"{typ}__{'+'.join(progs) if progs else 'gami'}"


def detect_programs(roots=SKILL_ROOTS) -> tuple[str, ...]:
    found = set()
    for root in roots:
        for key, (_, folder) in PROGRAMS.items():
            if (Path(root) / folder / "SKILL.md").is_file():
                found.add(key)
    return tuple(p for p in PROGRAM_ORDER if p in found)


# ================================================================ glify i rasteryzacja

_FONT_CACHE: dict | None = None


def _asset_text(name: str) -> str:
    if name in EMBEDDED_ASSETS:
        payload = "".join(EMBEDDED_ASSETS[name].split())
        if payload.startswith("z:"):
            return zlib.decompress(base64.b85decode(payload[2:])).decode("utf-8")
        if payload.startswith("b85:"):
            return base64.b85decode(payload[4:]).decode("utf-8")
        raise KartaError(f"Nieznane kodowanie zasobu {name}.")
    for folder in (ASSETS_DIR, HERE):
        if (folder / name).is_file():
            return (folder / name).read_text(encoding="utf-8")
    raise KartaError(f"Brak zasobu karty {name}.")


def load_font() -> dict:
    global _FONT_CACHE
    if _FONT_CACHE is None:
        doc = json.loads(_asset_text("geist_glify.json"))
        raw = zlib.decompress(base64.b85decode("".join(doc["dane"])))
        if hashlib.sha256(raw).hexdigest() != doc["sha256_json"]:
            raise KartaError("Plik glif\u00f3w jest uszkodzony (inny skr\u00f3t sha256).")
        _FONT_CACHE = json.loads(raw.decode("utf-8"))
    return _FONT_CACHE


def _weight(weight: str) -> dict:
    return load_font()["wagi"][weight]


def text_width(text: str, weight: str, size: float) -> float:
    w = _weight(weight)
    scale = size / w["upm"]
    total = 0
    prev = None
    for ch in text:
        g = w["glify"].get(ch)
        if g is None:
            raise KartaError(f"Znak spoza zestawu karty: {ch!r}")
        if prev is not None:
            total += w["kerning"].get(prev + ch, 0)
        total += g["a"]
        prev = ch
    return total * scale


def fit_size(text: str, weight: str, size: float, max_w: float, min_size: float = 0.5) -> float:
    """Najwi\u0119kszy rozmiar do `size`, przy kt\u00f3rym tekst mie\u015bci si\u0119 w `max_w` (krok 1 px)."""
    s = float(size)
    floor = size * min_size
    while s > floor and text_width(text, weight, s) > max_w:
        s -= 1.0
    return s


def _contour_segments(pts: list[int], scale: float, ox: float, oy: float):
    """Kontur TrueType (punkty x, y, na_krzywej) jako odcinki w pikselach."""
    n = len(pts) // 3
    if n == 0:
        return []
    P = [(ox + pts[3 * i] * scale, oy - pts[3 * i + 1] * scale, pts[3 * i + 2]) for i in range(n)]
    start = next((i for i in range(n) if P[i][2]), None)
    if start is None:  # same punkty kontrolne: pocz\u0105tek w po\u0142owie mi\u0119dzy pierwszym a drugim
        a, b = P[0], P[1 % n]
        P.insert(1, ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, 1))
        n += 1
        start = 1
    seq = P[start:] + P[:start] + [P[start]]
    segs = []
    cur = (seq[0][0], seq[0][1])
    ctrl = None
    for x, y, on in seq[1:]:
        if on:
            if ctrl is None:
                segs.append((cur, (x, y)))
            else:
                segs.extend(_quad(cur, ctrl, (x, y)))
                ctrl = None
            cur = (x, y)
        else:
            if ctrl is not None:
                mid = ((ctrl[0] + x) / 2, (ctrl[1] + y) / 2)
                segs.extend(_quad(cur, ctrl, mid))
                cur = mid
            ctrl = (x, y)
    if ctrl is not None:
        segs.extend(_quad(cur, ctrl, (seq[0][0], seq[0][1])))
    return segs


def _quad(p0, p1, p2):
    ddx = p0[0] - 2 * p1[0] + p2[0]
    ddy = p0[1] - 2 * p1[1] + p2[1]
    devsq = ddx * ddx + ddy * ddy
    if devsq < 0.333:
        return [(p0, p2)]
    n = 1 + int(math.floor(math.sqrt(math.sqrt(3.0 * devsq))))
    out = []
    prev = p0
    for i in range(1, n + 1):
        t = i / n
        mt = 1 - t
        pt = (mt * mt * p0[0] + 2 * mt * t * p1[0] + t * t * p2[0],
              mt * mt * p0[1] + 2 * mt * t * p1[1] + t * t * p2[1])
        out.append((prev, pt))
        prev = pt
    return out


class Coverage:
    """Bufor pokrycia z dok\u0142adnym polem pod odcinkiem (metoda akumulacji znakowanej)."""

    def __init__(self, w: int, h: int) -> None:
        self.w, self.h = w, h
        self.a = [0.0] * (w * h + 4)

    def line(self, p0, p1) -> None:
        if abs(p0[1] - p1[1]) <= 1e-9:
            return
        if p0[1] < p1[1]:
            d_sign = 1.0
        else:
            d_sign = -1.0
            p0, p1 = p1, p0
        dxdy = (p1[0] - p0[0]) / (p1[1] - p0[1])
        x = p0[0]
        if p0[1] < 0.0:
            x -= p0[1] * dxdy
        y_start = max(0, int(p0[1]))
        y_end = min(self.h, int(math.ceil(p1[1])))
        a = self.a
        w = self.w
        for y in range(y_start, y_end):
            linestart = y * w
            dy = min(y + 1.0, p1[1]) - max(float(y), p0[1])
            xnext = x + dxdy * dy
            d = dy * d_sign
            x0, x1 = (x, xnext) if x < xnext else (xnext, x)
            x0f_floor = math.floor(x0)
            x0i = int(x0f_floor)
            x1i = int(math.ceil(x1))
            if x0i < 0 or x1i > w - 1:  # bufor ma margines; poza nim to b\u0142\u0105d wywo\u0142ania, nie cichy zapis
                raise KartaError("Odcinek konturu poza buforem pokrycia.")
            if x1i <= x0i + 1:
                xmf = 0.5 * (x + xnext) - x0f_floor
                a[linestart + x0i] += d - d * xmf
                a[linestart + x0i + 1] += d * xmf
            else:
                s = 1.0 / (x1 - x0)
                x0f = x0 - x0f_floor
                a0 = 0.5 * s * (1.0 - x0f) * (1.0 - x0f)
                x1f = x1 - x1i + 1.0
                am = 0.5 * s * x1f * x1f
                a[linestart + x0i] += d * a0
                if x1i == x0i + 2:
                    a[linestart + x0i + 1] += d * (1.0 - a0 - am)
                else:
                    a1 = s * (1.5 - x0f)
                    a[linestart + x0i + 1] += d * (a1 - a0)
                    for xi in range(x0i + 2, x1i - 1):
                        a[linestart + xi] += d * s
                    a2 = a1 + (x1i - x0i - 3) * s
                    a[linestart + x1i - 1] += d * (1.0 - a2 - am)
                a[linestart + x1i] += d * am
            x = xnext


class Canvas:
    """Obraz RGB w pami\u0119ci (bajty), rysowanie bez bibliotek zewn\u0119trznych."""

    def __init__(self, w: int, h: int, bg) -> None:
        self.w, self.h = w, h
        self.px = bytearray(bytes(bg) * (w * h))

    def fill_rect(self, x0: int, y0: int, x1: int, y1: int, color) -> None:
        x0, y0 = max(0, x0), max(0, y0)
        x1, y1 = min(self.w, x1), min(self.h, y1)
        if x1 <= x0 or y1 <= y0:
            return
        row = bytes(color) * (x1 - x0)
        for y in range(y0, y1):
            i = (y * self.w + x0) * 3
            self.px[i:i + len(row)] = row

    def stroke_rect(self, x0: int, y0: int, x1: int, y1: int, t: int, color) -> None:
        self.fill_rect(x0, y0, x1, y0 + t, color)
        self.fill_rect(x0, y1 - t, x1, y1, color)
        self.fill_rect(x0, y0, x0 + t, y1, color)
        self.fill_rect(x1 - t, y0, x1, y1, color)

    def paste(self, img: "RGBImage", x: int, y: int) -> None:
        for row in range(img.h):
            ty = y + row
            if not 0 <= ty < self.h:
                continue
            sx0 = max(0, -x)
            sx1 = min(img.w, self.w - x)
            if sx1 <= sx0:
                continue
            src = img.px[(row * img.w + sx0) * 3:(row * img.w + sx1) * 3]
            di = (ty * self.w + x + sx0) * 3
            self.px[di:di + len(src)] = src

    def text(self, text: str, weight: str, size: float, x: float, baseline: float, color) -> float:
        """Tekst od lewej kraw\u0119dzi `x` na linii bazowej; zwraca szeroko\u015b\u0107 w pikselach."""
        w = _weight(weight)
        scale = size / w["upm"]
        segs = []
        pen = 0.0
        prev = None
        for ch in text:
            g = w["glify"][ch]
            if prev is not None:
                pen += w["kerning"].get(prev + ch, 0) * scale
            for contour in g["c"]:
                segs.extend(_contour_segments(contour, scale, x + pen, baseline))
            pen += g["a"] * scale
            prev = ch
        if not segs:
            return pen
        xs = [c for s in segs for c in (s[0][0], s[1][0])]
        ys = [c for s in segs for c in (s[0][1], s[1][1])]
        bx0, by0 = int(math.floor(min(xs))) - 1, int(math.floor(min(ys))) - 1
        bx1, by1 = int(math.ceil(max(xs))) + 2, int(math.ceil(max(ys))) + 2
        cov = Coverage(bx1 - bx0, by1 - by0)
        for (ax, ay), (bx, by) in segs:
            cov.line((ax - bx0, ay - by0), (bx - bx0, by - by0))
        self._blend(cov, bx0, by0, color)
        return pen

    def _blend(self, cov: Coverage, ox: int, oy: int, color) -> None:
        cr, cg, cb = color
        px = self.px
        a = cov.a
        for row in range(cov.h):
            ty = oy + row
            if not 0 <= ty < self.h:
                continue
            acc = 0.0
            base = row * cov.w
            for col in range(cov.w):
                acc += a[base + col]
                c = acc if acc >= 0 else -acc
                if c < 0.002:
                    continue
                tx = ox + col
                if not 0 <= tx < self.w:
                    continue
                if c > 1.0:
                    c = 1.0
                i = (ty * self.w + tx) * 3
                r, g, b = px[i], px[i + 1], px[i + 2]
                px[i] = int(r + (cr - r) * c + 0.5)
                px[i + 1] = int(g + (cg - g) * c + 0.5)
                px[i + 2] = int(b + (cb - b) * c + 0.5)

    def to_png(self) -> bytes:
        return encode_png(self.w, self.h, self.px)


# ================================================================ PNG

class RGBImage:
    def __init__(self, w: int, h: int, px: bytearray) -> None:
        self.w, self.h, self.px = w, h, px


def encode_png(w: int, h: int, rgb: bytes) -> bytes:
    stride = w * 3
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(raw), 6)) + chunk(b"IEND", b""))


MAX_PIXELS = 4096 * 4096


def decode_png(data: bytes, bg=(255, 255, 255), expected: tuple[int, int] | None = None) -> RGBImage:
    """PNG 8 bit: szaro\u015b\u0107, RGB, paleta, RGBA (przezroczysto\u015b\u0107 na kolor t\u0142a), bez przeplotu.

    Uszkodzony albo podejrzany plik (uci\u0119ty, za du\u017cy, bomba dekompresji, inne wymiary ni\u017c
    `expected`) ko\u0144czy si\u0119 `KartaError` przed alokacj\u0105 pami\u0119ci na obraz.
    """
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise KartaError("Plik sceny nie jest obrazem PNG.")
    pos = 8
    idat = bytearray()
    palette = None
    ihdr = None
    while pos < len(data):
        if pos + 12 > len(data):
            raise KartaError("Uci\u0119ty plik PNG sceny.")
        length = struct.unpack(">I", data[pos:pos + 4])[0]
        kind = data[pos + 4:pos + 8]
        if pos + 12 + length > len(data):
            raise KartaError("Uci\u0119ty plik PNG sceny.")
        body = data[pos + 8:pos + 8 + length]
        pos += 12 + length
        if kind == b"IHDR":
            if length != 13:
                raise KartaError("Uszkodzony nag\u0142\u00f3wek PNG sceny.")
            ihdr = struct.unpack(">IIBBBBB", body)
        elif kind == b"PLTE":
            palette = body
        elif kind == b"IDAT":
            idat += body
        elif kind == b"IEND":
            break
    if ihdr is None:
        raise KartaError("PNG bez nag\u0142\u00f3wka IHDR.")
    w, h, depth, ctype, _, _, interlace = ihdr
    if depth != 8 or interlace != 0 or ctype not in (0, 2, 3, 6):
        raise KartaError("Obs\u0142ugiwane s\u0105 sceny PNG 8 bit bez przeplotu (szaro\u015b\u0107, RGB, paleta, RGBA).")
    if w <= 0 or h <= 0 or w * h > MAX_PIXELS or (expected and (w, h) != tuple(expected)):
        raise KartaError(f"Scena ma wymiary {w}x{h}, oczekiwane {expected[0]}x{expected[1]}." if expected
                         else f"Scena ma niedozwolone wymiary {w}x{h}.")
    bpp = {0: 1, 2: 3, 3: 1, 6: 4}[ctype]
    stride = w * bpp
    want = h * (stride + 1)
    try:
        dec = zlib.decompressobj()
        raw = dec.decompress(bytes(idat), want)
        extra = dec.decompress(dec.unconsumed_tail, 1) if dec.unconsumed_tail else b""
    except zlib.error as exc:
        raise KartaError("Uszkodzone dane obrazu sceny.") from exc
    if len(raw) != want or extra:
        raise KartaError("Dane obrazu sceny maj\u0105 inn\u0105 d\u0142ugo\u015b\u0107 ni\u017c nag\u0142\u00f3wek.")
    out = bytearray(stride * h)
    prev = bytearray(stride)
    pos = 0
    for y in range(h):
        ftype = raw[pos]
        line = bytearray(raw[pos + 1:pos + 1 + stride])
        pos += 1 + stride
        if ftype == 1:
            for i in range(bpp, stride):
                line[i] = (line[i] + line[i - bpp]) & 0xFF
        elif ftype == 2:
            line = bytearray((a + b) & 0xFF for a, b in zip(line, prev))
        elif ftype == 3:
            for i in range(stride):
                left = line[i - bpp] if i >= bpp else 0
                line[i] = (line[i] + ((left + prev[i]) >> 1)) & 0xFF
        elif ftype == 4:
            for i in range(stride):
                a = line[i - bpp] if i >= bpp else 0
                b = prev[i]
                c = prev[i - bpp] if i >= bpp else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pred = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                line[i] = (line[i] + pred) & 0xFF
        elif ftype != 0:
            raise KartaError("Uszkodzony PNG sceny (nieznany filtr).")
        out[y * stride:(y + 1) * stride] = line
        prev = line
    if ctype == 2:
        return RGBImage(w, h, out)
    rgb = bytearray(w * h * 3)
    if ctype == 0:
        for i, v in enumerate(out):
            rgb[3 * i] = rgb[3 * i + 1] = rgb[3 * i + 2] = v
    elif ctype == 3:
        if palette is None:
            raise KartaError("PNG z palet\u0105 bez palety.")
        if max(out) * 3 + 3 > len(palette):
            raise KartaError("PNG sceny wskazuje kolor spoza palety.")
        for i, v in enumerate(out):
            rgb[3 * i:3 * i + 3] = palette[3 * v:3 * v + 3]
    else:
        for i in range(w * h):
            r, g, b, al = out[4 * i:4 * i + 4]
            rgb[3 * i] = (r * al + bg[0] * (255 - al) + 127) // 255
            rgb[3 * i + 1] = (g * al + bg[1] * (255 - al) + 127) // 255
            rgb[3 * i + 2] = (b * al + bg[2] * (255 - al) + 127) // 255
    return RGBImage(w, h, rgb)


# ================================================================ sceny

def scene_programs(key: str) -> tuple[str, ...]:
    """Programy (towarzysze) widoczne na scenie o danym kluczu; `typ__gami` to sam Gami."""
    _, _, progs = key.partition("__")
    return () if progs in ("", "gami") else tuple(progs.split("+"))


def scene_fallbacks(key: str) -> list[str]:
    """REGU\u0141A ZAST\u0118PCZA SCENY (jawna, decyzja @cto 01.12.2026).

    Kolejno\u015b\u0107 kandydat\u00f3w dla typu i zestawu program\u00f3w uczestnika:
    1. dok\u0142adny zestaw uczestnika,
    2. coraz mniejsze podzbiory jego program\u00f3w (najpierw wi\u0119ksze; przy r\u00f3wnej liczno\u015bci
       kolejno\u015b\u0107 PROGRAM_ORDER: Master, Next Level, AI Marketing Lab, Czujka),
    3. na ko\u0144cu sam Gami (`typ__gami`).
    Nigdy nadzbi\u00f3r ani zestaw z programem, kt\u00f3rego uczestnik nie ma: na karcie nie stoi
    towarzysz cudzego programu. Pierwszy kandydat obecny w manife\u015bcie wygrywa, wi\u0119c wynik
    to najwi\u0119kszy dost\u0119pny zestaw z\u0142o\u017cony wy\u0142\u0105cznie z program\u00f3w uczestnika.
    """
    typ, _, progs = key.partition("__")
    progs_list = [] if progs in ("", "gami") else progs.split("+")
    out = [key]
    n = len(progs_list)
    for size in range(n - 1, 0, -1):
        subsets = []

        def rec(start, cur):
            if len(cur) == size:
                subsets.append(list(cur))
                return
            for i in range(start, n):
                rec(i + 1, cur + [progs_list[i]])

        rec(0, [])
        out.extend(scene_key(typ, s) for s in subsets)
    out.append(scene_key(typ, ()))
    return out


def _load_manifest(folder: Path) -> dict:
    path = folder / SCENE_MANIFEST
    if not path.is_file():
        raise KartaError(f"Brak manifestu scen {path}.")
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("contract") != "rok_z_ai_karta_sceny_v1":
        raise KartaError("Manifest scen ma nieznany kontrakt.")
    return data


SCENE_FILE_RE = re.compile(r"^[a-z0-9_+.-]{1,120}\.png$")
MAX_DOWNLOAD = 8 * 1024 * 1024


def _scene_path(folder: Path, name) -> Path:
    """Plik sceny z manifestu: sama nazwa, bez katalog\u00f3w i bez wyj\u015bcia poza folder scen."""
    if not isinstance(name, str) or not SCENE_FILE_RE.match(name) or ".." in name:
        raise KartaError(f"Niedozwolona nazwa pliku sceny w manife\u015bcie: {name!r}.")
    path = (folder / name).resolve()
    if path.parent != folder.resolve():
        raise KartaError(f"Plik sceny poza folderem scen: {name!r}.")
    return path


def _download(url: str) -> bytes:
    import http.client
    import urllib.error
    import urllib.request  # tylko pobranie publicznych scen, bez danych uczestnika

    req = urllib.request.Request(url, headers={"User-Agent": "aibl-karta-roku/1"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310 (adres sta\u0142y z wydania)
            body = resp.read(MAX_DOWNLOAD + 1)
    except urllib.error.HTTPError as exc:
        raise KartaError(f"Sceny karty s\u0105 niedost\u0119pne na serwerze (kod {exc.code}). Spr\u00f3buj p\u00f3\u017aniej albo podaj --sceny KATALOG.") from exc
    except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError) as exc:
        raise KartaError(f"Nie uda\u0142o si\u0119 pobra\u0107 scen karty ({exc.__class__.__name__}). Sprawd\u017a internet.") from exc
    if len(body) > MAX_DOWNLOAD:
        raise KartaError("Plik sceny jest wi\u0119kszy ni\u017c dopuszczalny. Przerywam.")
    return body


def _url(name: str) -> str:
    from urllib.parse import quote

    return SCENES_BASE_URL.rstrip("/") + "/" + quote(name)


def fetch_scenes(programs, folder: Path = SCENE_CACHE) -> Path:
    """Pobiera manifest i wszystkie sceny zestawu program\u00f3w do pami\u0119ci podr\u0119cznej.

    Prywatno\u015b\u0107: adres zawiera wy\u0142\u0105cznie nazwy publicznych plik\u00f3w. Pobierane s\u0105 sceny wszystkich
    typ\u00f3w dla zestawu program\u00f3w (i mniejszych zestaw\u00f3w), wi\u0119c host nie poznaje typu ani liczb;
    widzi zestaw program\u00f3w, kt\u00f3ry firma i tak zna ze sprzeda\u017cy. Gdy sie\u0107 nie dzia\u0142a, a zapisany
    manifest ma skr\u00f3t z wydania, karta powstaje z pami\u0119ci podr\u0119cznej.
    """
    if not SCENES_BASE_URL or not SCENES_MANIFEST_SHA256:
        raise KartaError("Sceny karty nie s\u0105 jeszcze opublikowane. Podaj --sceny KATALOG.")
    folder.mkdir(parents=True, exist_ok=True)
    cached = folder / SCENE_MANIFEST
    try:
        raw = _download(_url(SCENE_MANIFEST))
    except KartaError:
        if cached.is_file() and hashlib.sha256(cached.read_bytes()).hexdigest() == SCENES_MANIFEST_SHA256:
            return folder
        raise
    if hashlib.sha256(raw).hexdigest() != SCENES_MANIFEST_SHA256:
        raise KartaError("Manifest scen ma inny skr\u00f3t ni\u017c w wydaniu skilla. Przerywam.")
    try:
        scenes = json.loads(raw.decode("utf-8"))["sceny"]
    except (ValueError, KeyError, TypeError) as exc:
        raise KartaError("Manifest scen jest uszkodzony.") from exc
    cached.write_bytes(raw)
    wanted = set()
    for typ in TYPES:
        wanted.update(scene_fallbacks(scene_key(typ, programs)))
    for key in sorted(wanted):
        entry = scenes.get(key)
        if not entry:
            continue
        target = _scene_path(folder, entry.get("plik"))
        if target.is_file() and hashlib.sha256(target.read_bytes()).hexdigest() == entry["sha256"]:
            continue
        body = _download(_url(entry["plik"]))
        if hashlib.sha256(body).hexdigest() != entry["sha256"]:
            raise KartaError(f"Scena {key} ma inny skr\u00f3t ni\u017c w manife\u015bcie. Przerywam.")
        target.write_bytes(body)
    return folder


def scene_candidates(key: str, look: str) -> list[str]:
    """Kandydaci sceny w kolejno\u015bci: \u0142a\u0144cuch zast\u0119pczy typu, potem typu wiod\u0105cego wygl\u0105du.

    Ka\u017cdy kandydat ma wy\u0142\u0105cznie programy z klucza uczestnika (regu\u0142a w `scene_fallbacks`).
    """
    progs_t = scene_programs(key)
    own = scene_fallbacks(key)
    candidates = own + [c for c in scene_fallbacks(scene_key(LOOK_LEAD_TYPE[look], progs_t)) if c not in own]
    allowed = set(progs_t)
    for candidate in candidates:
        if not set(scene_programs(candidate)) <= allowed:  # bezpiecznik regu\u0142y zast\u0119pczej
            raise KartaError(f"Scena {candidate} ma towarzysza spoza program\u00f3w uczestnika.")
    return candidates


def load_scene(key: str, look: str, folder: Path) -> tuple[RGBImage, str]:
    manifest = _load_manifest(folder)
    for candidate in scene_candidates(key, look):
        entry = manifest["sceny"].get(candidate)
        if not entry:
            continue
        path = _scene_path(folder, entry.get("plik"))
        if not path.is_file():
            continue
        body = path.read_bytes()
        if hashlib.sha256(body).hexdigest() != entry["sha256"]:
            raise KartaError(f"Scena {candidate} ma inny skr\u00f3t ni\u017c w manife\u015bcie.")
        return decode_png(body, LOOKS[look]["bg"], LOOKS[look]["scene_size"]), candidate
    raise KartaError(f"Brak sceny dla {key} ani dla \u017cadnego mniejszego zestawu.")


# ================================================================ sk\u0142ad karty

def _stats_row(c: Canvas, items: list[str], spec: dict, base: float, ink) -> None:
    """Statystyki w jednym wierszu, roz\u0142o\u017cone na ca\u0142\u0105 szeroko\u015b\u0107, z pionowymi kreskami."""
    if not items:
        return
    weight, size = spec["w"], spec["size"]
    x0, x1 = spec["x0"], spec["x1"]
    min_gap = size * 1.4
    while size > 20:
        widths = [text_width(t, weight, size) for t in items]
        if sum(widths) + min_gap * (len(items) - 1) <= x1 - x0:
            break
        size -= 1
        min_gap = size * 1.4
    widths = [text_width(t, weight, size) for t in items]
    gap = (x1 - x0 - sum(widths)) / (len(items) - 1) if len(items) > 1 else 0
    x = float(x0)
    bar_h = round(size * 1.05)
    for i, t in enumerate(items):
        c.text(t, weight, size, x, base, ink)
        x += widths[i]
        if i < len(items) - 1:
            bx = int(round(x + gap / 2))
            c.fill_rect(bx - 1, int(base - size * 0.82), bx + 2, int(base - size * 0.82) + bar_h, ink)
            x += gap


def _stats_left_size(items: list[str], spec: dict, gap: float = 96) -> float:
    weight, size = spec["w"], spec["size"]
    avail = spec["x1"] - spec["x0"]
    while size > 20 and sum(text_width(t, weight, size) for t in items) + gap * (len(items) - 1) > avail:
        size -= 1
    return size


def _stats_left(c: Canvas, items: list[str], spec: dict, base: float, ink, gap: float = 96) -> None:
    """Statystyki od lewej kraw\u0119dzi ze sta\u0142ym odst\u0119pem i kresk\u0105 (wygl\u0105d B)."""
    weight, size = spec["w"], _stats_left_size(items, spec, gap)
    x = float(spec["x0"])
    for i, t in enumerate(items):
        x += c.text(t, weight, size, x, base, ink)
        if i < len(items) - 1:
            bx = int(round(x + gap / 2))
            c.fill_rect(bx - 1, int(base - size * 0.82), bx + 2, int(base - size * 0.82) + round(size * 1.05), ink)
            x += gap


def _year_map(c: Canvas, nums: dict, spec: dict, dy: int, look_bg) -> None:
    """Mapa roku: tygodnie w kolumnach, dni tygodnia w wierszach, bez dat i podpis\u00f3w.

    Dni z listy dni aktywnych dostaj\u0105 jasny fiolet, dni najd\u0142u\u017cszej serii pe\u0142ny fiolet.
    Bez listy dni (statystyki z pliku) miesi\u0105c dostaje odcie\u0144 wed\u0142ug liczby dni aktywnych.
    """
    cell = spec["cell"]
    jan1 = dt.date(YEAR, 1, 1)
    cols = ((dt.date(YEAR, 12, 31) - jan1).days + jan1.weekday()) // 7 + 1
    x0 = (c.w - cols * cell) // 2
    y0 = spec["y"] + dy
    active = set(nums.get("dni_lista") or [])
    streak = set()
    if nums.get("seria_od") and nums.get("seria_do"):
        d = dt.date.fromisoformat(nums["seria_od"])
        end = dt.date.fromisoformat(nums["seria_do"])
        while d <= end:
            streak.add(d.isoformat())
            d += dt.timedelta(days=1)
    month_share = {}
    if not active:
        names = list(MIESIAC_MIEJSCOWNIK)
        for idx, name in enumerate(names, start=1):
            days_in = (dt.date(YEAR + (idx == 12), idx % 12 + 1, 1) - dt.date(YEAR, idx, 1)).days
            month_share[idx] = min(1.0, nums.get("miesiace", {}).get(name, 0) / days_in)
    light = tuple(int(255 + (v - 255) * 0.35) for v in VIOLET)
    day = jan1
    while day.year == YEAR:
        idx = (day - jan1).days + jan1.weekday()
        cx, cy = x0 + (idx // 7) * cell, y0 + (idx % 7) * cell
        iso = day.isoformat()
        if iso in streak:
            color = VIOLET
        elif iso in active:
            color = light
        elif month_share.get(day.month):
            t = 0.12 + 0.3 * month_share[day.month]
            color = tuple(int(255 + (v - 255) * t) for v in VIOLET)
        else:
            color = WHITE
        c.fill_rect(cx, cy, cx + cell, cy + cell, color)
        day += dt.timedelta(days=1)
    line = spec["line"]
    for col in range(cols + 1):
        c.fill_rect(x0 + col * cell, y0, x0 + col * cell + 1, y0 + 7 * cell + 1, line)
    for row in range(8):
        c.fill_rect(x0, y0 + row * cell, x0 + cols * cell + 1, y0 + row * cell + 1, line)


def _footer_layout(programs: list[str], weight: str, size: float, avail: float, height: float,
                   base_step: float, cap: float) -> tuple[list[str], float, float]:
    """Programy w stopce: jeden w linii albo po dwa w linii, w wariancie z najwi\u0119kszym krojem.

    `height` to odleg\u0142o\u015b\u0107 od g\u00f3rnej granicy stopki (pod kresk\u0105 albo statystykami) do ostatniej
    linii bazowej. Linie nigdy nie wchodz\u0105 na kresk\u0119, a ka\u017cda mie\u015bci si\u0119 obok adresu.
    """
    def packed(items: list[str]) -> list[str]:
        if len(items) <= 2:
            return items
        half = (len(items) + 1) // 2
        return [", ".join(items[:half]), ", ".join(items[half:])]

    best = None
    for lines in (programs, packed(programs)):
        if not lines:
            return [], size, base_step
        s = min(fit_size(t, weight, size, avail, min_size=0.4) for t in lines)
        n = len(lines)
        if n > 1:
            step = base_step if s >= size else s * 1.25
            if step * (n - 1) + cap * s > height:  # za wysoko: zmniejsz razem kr\u00f3j i odst\u0119p
                s = min(s, height / (1.25 * (n - 1) + cap))
                step = s * 1.25
        else:
            step = base_step
        if best is None or s > best[1] + 0.01:
            best = (lines, s, step)
    return best[0], float(int(best[1])), float(round(best[2]))


def _footer(c: Canvas, programs: list[str], spec: dict, dy: int, ink) -> None:
    weight, size = spec["w"], spec["size"]
    x, right = spec["x"], spec["url_right"]
    url_w = text_width(URL, weight, size)
    avail = right - url_w - 40 - x
    b0, b1 = spec["bases"]
    cap = _weight(weight)["cap"] / _weight(weight)["upm"]
    lines, size, step = _footer_layout(list(programs), weight, size, avail, b1 - spec["top"], b1 - b0, cap)
    bases = [b1 - step * (len(lines) - 1 - i) for i in range(len(lines))]
    for t, base in zip(lines, bases):
        c.text(t, weight, size, x, base + dy, ink)
    c.text(URL, weight, spec["size"], right - text_width(URL, weight, spec["size"]), b1 + dy, ink)


def _badge(c: Canvas, box, dy: int, ink) -> None:
    x0, y0, x1, y1 = box
    c.stroke_rect(x0, y0 + dy, x1, y1 + dy, 3, VIOLET)
    size = (y1 - y0) * 0.52
    w = text_width("WZ\u00d3R", "bold", size)
    c.text("WZ\u00d3R", "bold", size, (x0 + x1) / 2 - w / 2, (y0 + y1) / 2 + size * 0.36 + dy, ink)


def _place(c: Canvas, text: str, spec: dict, dy: int, color, size: float | None = None) -> None:
    size = size or spec["size"]
    if "max_w" in spec:
        size = fit_size(text, spec["w"], size, spec["max_w"])
    if "cx" in spec:
        x = spec["cx"] - text_width(text, spec["w"], size) / 2
    else:
        x = spec["x"]
    c.text(text, spec["w"], size, x, spec["base"] + dy, color)


def ink_extent(text: str, weight: str, size: float) -> tuple[float, float]:
    """Pionowy zasi\u0119g farby tekstu wzgl\u0119dem linii bazowej: (g\u00f3ra nad lini\u0105, d\u00f3\u0142 pod lini\u0105)."""
    w = _weight(weight)
    scale = size / w["upm"]
    ys = [pts[i + 1] for ch in text for pts in w["glify"][ch]["c"] for i in range(0, len(pts), 3)]
    if not ys:
        return 0.0, 0.0
    return max(ys) * scale, max(0.0, -min(ys) * scale)


def _flow_b(c: Canvas, plan: dict, look: dict, dy: int, ink) -> None:
    """Wygl\u0105d B: liczba bohater, tu\u017c pod ni\u0105 podpis (albo dwie statystyki), ni\u017cej reszta statystyk.

    Odst\u0119py liczone po farbie liter: mapa do liczby, podpis do statystyk i statystyki do kreski
    s\u0105 r\u00f3wne, a podpis stoi pod liczb\u0105 w sta\u0142ym, ciasnym odst\u0119pie jak w wygl\u0105dzie A.
    """
    flow, hero, label, st = look["flow"], look["hero"], look["label"], look["stats"]
    hsize = fit_size(plan["liczba_bohater"], hero["w"], hero["size"], hero["max_w"])
    h_top, h_bot = ink_extent(plan["liczba_bohater"], hero["w"], hsize)
    stats = list(plan["statystyki"])
    rows = []  # (rysowanie, g\u00f3ra farby, d\u00f3\u0142 farby)
    if plan["podpis_liczby"]:
        t = plan["podpis_liczby"]
        rows.append((lambda b, t=t: c.text(t, label["w"], label["size"], label["x"], b, ink),
                     *ink_extent(t, label["w"], label["size"])))
        groups = [stats] if stats else []
    else:
        groups = [g for g in (stats[:2], stats[2:]) if g]
    for g in groups:
        size = _stats_left_size(g, st)
        top, bot = ink_extent("".join(g), st["w"], size)
        # kreska mi\u0119dzy statystykami si\u0119ga od size*0.82 nad lini\u0105 do size*0.23 pod ni\u0105
        if len(g) > 1:
            top, bot = max(top, size * 0.82), max(bot, size * 1.05 - size * 0.82)
        rows.append((lambda b, g=g: _stats_left(c, g, st, b, ink), top, bot))
    # podpis albo pierwszy wiersz tu\u017c pod liczb\u0105: sta\u0142e piksele od linii bazowej, nigdy na ogonkach liter
    tight = max(flow["tight"], h_bot + 6)
    used = h_top + (tight + rows[0][1] + rows[0][2] if rows else h_bot)
    used += sum(r[1] + r[2] for r in rows[1:])
    gaps = 1 + max(len(rows) - 1, 0) + 1
    gap = (flow["bottom"] - flow["top"] - used) / gaps
    y = flow["top"] + gap + h_top
    c.text(plan["liczba_bohater"], hero["w"], hsize, hero["x"], round(y) + dy, ink)
    if rows:
        y += tight + rows[0][1]
        rows[0][0](round(y) + dy)
        y += rows[0][2]
        for draw, top, bot in rows[1:]:
            y += gap + top
            draw(round(y) + dy)
            y += bot


def render(plan: dict, nums: dict, scene: RGBImage, fmt: str = "4x5", wzor: bool = False) -> Canvas:
    look = LOOKS[plan["wyglad"]]
    width, height, dy = FORMATS[fmt]
    ink = look["ink"]
    c = Canvas(width, height, look["bg"])
    sx, sy = look["scene_at"]
    c.paste(scene, sx, sy + dy)
    for (x0, y0, x1, y1), t in look.get("frame", []):
        c.stroke_rect(x0, y0 + dy, x1, y1 + dy, t, ink)
    h = look["header"]
    c.text(h["text"], h["w"], h["size"], h["x"], h["base"] + dy, ink)
    if wzor:
        _badge(c, look["badge"], dy, ink)
    _place(c, plan["nazwa_typu"], look["type"], dy, look["type"]["color"])
    if "map" in look:
        _year_map(c, nums, look["map"], dy, look["bg"])
    stats = list(plan["statystyki"])
    st = look["stats"]
    if "flow" in look:  # wygl\u0105d B: podpis albo dwie statystyki, ni\u017cej reszta, r\u00f3wne odst\u0119py
        _flow_b(c, plan, look, dy, ink)
    else:
        _place(c, plan["liczba_bohater"], look["hero"], dy, ink)
        if plan["podpis_liczby"]:
            _place(c, plan["podpis_liczby"], look["label"], dy, ink)
        _stats_row(c, stats, st, st["base"] + dy, ink)
    for x0, y0, x1, y1 in look["rules"]:
        c.fill_rect(x0, y0 + dy, x1, y1 + dy, ink)
    _footer(c, plan["programy"], look["footer"], dy, ink)
    return c


# ================================================================ liczenie w procesie

def count_here(year: int = YEAR, licznik: str | None = None) -> dict:
    """Uruchamia licznik z tego samego katalogu (albo wskazanego) i dok\u0142ada list\u0119 dni aktywnych.

    Lista dni zostaje w pami\u0119ci procesu i s\u0142u\u017cy wy\u0142\u0105cznie mapie roku; nie trafia na kart\u0119
    jako daty ani do \u017cadnego pliku.
    """
    import types

    # W pliku skilla licznik jest osadzony i ma pierwsze\u0144stwo: przy uruchomieniu z potoku
    # (`python3 -`) folder bie\u017c\u0105cy uczestnika nie mo\u017ce podsun\u0105\u0107 innego licznika.
    path = Path(licznik) if licznik else HERE / "rok_z_ai_statystyki.py"
    if not licznik and "rok_z_ai_statystyki.py" in EMBEDDED_ASSETS:
        source = _asset_text("rok_z_ai_statystyki.py")
    elif path.is_file():
        source = path.read_text(encoding="utf-8")
    else:
        raise KartaError("Nie znalaz\u0142em licznika rok_z_ai_statystyki.py. Podaj --statystyki PLIK.json.")
    mod = types.ModuleType("rok_z_ai_statystyki")
    mod.__file__ = str(path)
    previous = sys.modules.get("rok_z_ai_statystyki")
    sys.modules["rok_z_ai_statystyki"] = mod  # dataclasses i typy szukaj\u0105 modu\u0142u po nazwie
    try:
        exec(compile(source, str(path), "exec"), mod.__dict__)  # noqa: S102 (licznik z tego samego wydania)
        mod = sys.modules.get("rok_z_ai_statystyki", mod)  # wska\u017anik zgodno\u015bci podmienia modu\u0142 na \u017ar\u00f3d\u0142o
    finally:
        if previous is not None:
            sys.modules["rok_z_ai_statystyki"] = previous
        else:
            sys.modules.pop("rok_z_ai_statystyki", None)
    claude = mod.collect_claude(os.path.expanduser("~/.claude/projects"), year, True)
    codex = mod.collect_codex(os.path.expanduser("~/.codex"), year, True)
    report = mod.build_report(year, claude, codex, 30)
    report["dni_lista"] = sorted({t.date().isoformat() for t in claude.events + codex.events})
    return report


# ================================================================ CLI

def _out_paths(folder: Path) -> dict[str, Path]:
    target = folder / "karty-roku"
    target.mkdir(parents=True, exist_ok=True)
    n = 1
    while True:
        suffix = "" if n == 1 else f"-{n}"
        paths = {f: target / f"moj-rok-z-ai-{YEAR}-{f}{suffix}.png" for f in FORMATS}
        if not any(p.exists() for p in paths.values()):
            return paths
        n += 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Karta M\u00f3j rok z AI 2026, liczona i sk\u0142adana lokalnie.")
    ap.add_argument("--statystyki", help="Plik JSON z licznika rok_z_ai_statystyki.py. Bez niego licz\u0119 teraz.")
    ap.add_argument("--licznik", help="\u015acie\u017cka licznika, gdy nie le\u017cy obok tego pliku.")
    ap.add_argument("--programy", help="Programy uczestnika, np. master,nextlevel. Bez tego: wykrycie skilli.")
    ap.add_argument("--edycja-master", help="Edycja AI Biznes Lab - Master na karcie (IV, V, VI, VII).")
    ap.add_argument("--forma", choices=("m", "k"), default="m", help="Forma nazwy typu: m albo k.")
    ap.add_argument("--typ", choices=sorted(TYPES), help="Inny pasuj\u0105cy typ ni\u017c domy\u015blny.")
    ap.add_argument("--wyglad", choices=sorted(LOOKS), help="Inny wygl\u0105d ni\u017c wynikaj\u0105cy z typu.")
    ap.add_argument("--sceny", help="Katalog scen z manifestem sceny.json. Bez tego: pobranie scen.")
    ap.add_argument("--folder", help="Folder roboczy; karty l\u0105duj\u0105 w FOLDER/karty-roku/.")
    ap.add_argument("--podglad", action="store_true", help="Tylko plan karty jako JSON, bez obrazu.")
    ap.add_argument("--wzor", action="store_true", help="Plakietka WZ\u00d3R (projekty do oceny, nie karta uczestnika).")
    args = ap.parse_args(argv)
    try:  # konsola Windows z angielskim ustawieniem regionalnym nie zna \u201e\u0119\u201d
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
        sys.stderr.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    except (AttributeError, ValueError, OSError):
        pass
    try:
        if args.statystyki:
            report = json.loads(Path(args.statystyki).read_text(encoding="utf-8"))
        else:
            report = count_here(YEAR, args.licznik)
        nums = card_numbers(report)
        if args.programy:
            programs = tuple(p for p in PROGRAM_ORDER if p in {x.strip() for x in args.programy.split(",")})
            unknown = {x.strip() for x in args.programy.split(",")} - set(PROGRAMS) - {""}
            if unknown:
                raise KartaError(f"Nieznane programy: {', '.join(sorted(unknown))}.")
        else:
            programs = detect_programs()
        plan = plan_card(nums, programs, args.forma, args.typ, args.wyglad, args.edycja_master)
        if args.podglad:
            print(json.dumps(plan, ensure_ascii=False, indent=2))
            return 0
        if not args.folder:
            raise KartaError("Podaj --folder, gdzie zapisa\u0107 kart\u0119, albo --podglad.")
        folder = Path(args.sceny) if args.sceny else fetch_scenes(programs)
        scene, used = load_scene(plan["scena"], plan["wyglad"], folder)
        paths = _out_paths(Path(args.folder))
        for fmt, path in paths.items():
            png = render(plan, nums, scene, fmt, args.wzor).to_png()
            with open(path, "xb") as fh:  # nigdy nie nadpisuje wcze\u015bniejszej karty
                fh.write(png)
            print(path.resolve())
        if used != plan["scena"]:
            print(f"Uwaga: scena zast\u0119pcza {used} (brak sceny {plan['scena']}).", file=sys.stderr)
        return 0
    except (ValueError, KeyError, TypeError, AttributeError, OSError) as exc:
        if not isinstance(exc, KartaError):
            exc = KartaError(f"Uszkodzony plik wej\u015bciowy albo brak dost\u0119pu ({exc.__class__.__name__}).")
        print(f"B\u0141\u0104D: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
