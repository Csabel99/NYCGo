"""Compare the ranking with reference lists and simple baselines."""
import json,re
from pathlib import Path
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parent.parent

def key(name):
    return re.sub(r'[^a-z0-9]','',name.casefold().replace('the ',''))

def evaluate():
    records=json.loads((ROOT/'data/processed/scenic_model_features.json').read_text())
    all_parks=pd.DataFrame(records)
    parks=all_parks[all_parks.eligible].sort_values(['scenic_score','park_name'],ascending=[False,True]).copy()
    parks['rank']=np.arange(1,len(parks)+1)
    area=parks.sort_values(['area_acres','park_name'],ascending=[False,True]).park_id.tolist()
    names={key(r.park_name):r for r in parks.itertuples()}
    # Match different spellings of the same place.
    aliases={'batterypark':'battery','snugharbor':'snugharborculturalcenter'}
    lists=json.loads((ROOT/'data/validation/editorial_benchmarks.json').read_text())['lists']
    detail=[]; summaries=[]
    for source in lists:
        found=[]
        for name in source['parks']:
            k=key(name); r=names.get(aliases.get(k,k))
            if name == 'Columbus Park':
                r = next((v for v in parks.itertuples() if key(v.park_name)==k and v.borough=='Manhattan'), None)
            row={'list':source['name'],'listed_park':name,'matched_park':r.park_name if r else None,
                 'rank':int(r.rank) if r else None,'score':r.scenic_score if r else None,
                 'note':'Greenbelt is a park system, not matched to one park boundary' if name=='Staten Island Greenbelt' else ''}
            detail.append(row)
            if r:found.append(r.park_id)
        summary={'list':source['name'],'url':source['url'],'listed':len(source['parks']),'eligible_matches':len(found)}
        for n in [20,50,100]:
            hits=len(set(found)&set(parks.head(n).park_id))
            summary[f'model_hits_at_{n}']=hits
            summary[f'area_baseline_hits_at_{n}']=len(set(found)&set(area[:n]))
            summary[f'random_expected_hits_at_{n}']=round(len(found)*min(n,len(parks))/max(len(parks),1),2)
        summaries.append(summary)
    config=json.loads((ROOT/'scenic_model_config.json').read_text())
    comp=pd.DataFrame(parks.components.tolist(),index=parks.index)
    top=set(parks.head(20).park_id);sensitivity=[]
    for feature in config['weights']:
        for factor in [.8,1.2]:
            w=dict(config['weights']);w[feature]*=factor;total=sum(w.values())
            scores=sum(comp[k]*v/total for k,v in w.items())
            ids=set(parks.loc[scores.sort_values(ascending=False).head(20).index,'park_id'])
            sensitivity.append({'feature':feature,'multiplier':factor,'top20_retained':len(top&ids)})
    report={'total_grouped_properties':len(all_parks),'eligible_parks':len(parks),
            'missing_terrain_eligible':int(parks.relief_m.isna().sum()),'benchmarks':summaries,
            'sensitivity':sensitivity,'park_checks':detail,
            'limitations':['Lists are editorial and include recreation/popularity, not just scenery.',
              'No training or tuning on these lists; this is a diagnostic, not a held-out statistical accuracy estimate.',
              'Missing city boundaries and parks outside NYC Parks jurisdiction reduce coverage.',
              'Land cover, terrain and monuments do not establish unobstructed skyline visibility.']}
    (ROOT/'data/validation/scenic_model_report.json').write_text(json.dumps(report,indent=2))
    pd.DataFrame(detail).to_csv(ROOT/'data/validation/benchmark_park_results.csv',index=False)
    print(json.dumps({k:v for k,v in report.items() if k not in ['park_checks','sensitivity']},indent=2))
    print(pd.DataFrame(detail).to_string(index=False))
    return report

if __name__=='__main__':evaluate()
