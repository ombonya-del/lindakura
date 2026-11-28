"""Estimate women's share of registered voters per county.
Inputs: KNBS 2019 census single-year age x sex x county (rKenyaCensus V3_T2.3),
IEBC 2022 registered voters per constituency, IEBC national 2022 share of women (49.12%),
IEBC 2017->2022 youth enrolment change (female -7.75%, male -2.89%)."""
import csv,json,re,sys,pyreadr
NAT_SHARE=0.4912
YOUTH=(1-0.0775)/(1-0.0289)          # ~0.950
norm=lambda s:re.sub(r"[^a-z]","",s.lower().replace("city",""))
df=pyreadr.read_r(sys.argv[1])["V3_T2.3"]; a=df[df.SubCounty=="ALL"]
cen={}
for c,g in a.groupby("County"):
  e={"f15":0,"m15":0,"fco":0,"mco":0}
  for _,r in g.iterrows():
    age=r.Age
    if age=="100+": n=100
    elif age.isdigit(): n=int(age)
    else: continue
    if n>=15: e["f15"]+=r.Female; e["m15"]+=r.Male
    if 11<=n<=14: e["fco"]+=r.Female; e["mco"]+=r.Male
  cen[norm(c)]=e
reg={}
for r in csv.DictReader(open(sys.argv[2])):
  k=norm(r["county_name"]); reg[k]=reg.get(k,0)+int(r["registered_voters"])
assert set(reg)==set(cen),(set(reg)^set(cen))
E=sum(v["f15"]+v["m15"] for v in cen.values()); R=sum(reg.values()); covn=R/E
def run(theta0,beta,y=YOUTH):
  out={}
  for k,e in cen.items():
    Ef,Em,Rc=e["f15"],e["m15"],reg[k]; cov=Rc/(Ef+Em)
    th=theta0*(min(cov,1.2)/covn)**beta
    pm=Rc/(th*Ef+Em); pf=min(.98,th*pm)
    F=Ef*pf; M=Rc-F
    Pf=e["fco"]+max(0,Ef-F); Pm=e["mco"]+max(0,Em-M)
    ny=th*y
    out[k]=dict(share=F/Rc,new=ny*Pf/(ny*Pf+Pm),F=F,M=M,R=Rc,cov=cov,miss=max(0,Ef*pm-F),Ef=Ef,Em=Em)
  return out
def calib(beta):
  lo,hi=.5,1.2
  for _ in range(60):
    mid=(lo+hi)/2; o=run(mid,beta); s=sum(v["F"] for v in o.values())/R
    lo,hi=(mid,hi) if s<NAT_SHARE else (lo,mid)
  return mid
grid={b:calib(b) for b in (0,.3,.6)}
central=run(grid[.3],.3)
res={}
for k,v in central.items():
  sh=[run(grid[b],b,y)[k] for b in grid for y in (.90,YOUTH,1.0)]
  r=lambda x:round(100*x,1)
  res[k]=dict(all=dict(est=r(v["share"]),lo=r(min(s["share"] for s in sh)-.005),hi=r(max(s["share"] for s in sh)+.005)),
    fresh=dict(est=r(v["new"]),lo=r(min(s["new"] for s in sh)-.005),hi=r(max(s["new"] for s in sh)+.005)),
    reg=v["R"],women=round(v["F"]),missing=round(v["miss"]),cov=r(v["cov"]),eligW=round(v["Ef"]),eligM=round(v["Em"]))
json.dump(dict(theta=grid,covn=covn,R=R,E=E,counties=res),open(sys.argv[3],"w"),indent=1)
print("R",R,"E",E,"cov",round(covn,3),"theta",grid)
print("national new share",round(100*sum(central[k]["new"]*1 for k in central)/len(central),2))
for k,v in sorted(res.items(),key=lambda x:x[1]["all"]["est"]):print(k,v["all"],v["fresh"],v["cov"],v["missing"])
