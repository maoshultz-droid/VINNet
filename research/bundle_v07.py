"""Create a private offline bundle without evaluation rows or VIN serials."""
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from .ranker_v07 import ROOT, sha


def build():
    policy=json.loads((ROOT/"policy.json").read_text())
    model=policy["selected"]
    split=json.loads((ROOT/"split.json").read_text())
    train=ROOT/"train.parquet"
    weights=ROOT/(model+".cbm")
    if sha(train)!=split["splits"]["train"]["sha256"] or sha(weights)!=policy[model]["sha256"]:
        raise ValueError("Input drift")
    target=ROOT/"vinnet-ua-v07.zip"
    with ZipFile(target,"w",compression=ZIP_DEFLATED) as archive:
        for p in (weights,train,Path(__file__).with_name("ranker_v07.py")):
            archive.write(p,p.name)
        archive.writestr("policy.json",json.dumps({"selected":model,model:policy[model]}))
        archive.writestr("split.json",json.dumps(dict(source=split["source"],overlap=split["overlap"],
                         splits={"train":split["splits"]["train"]})))
        archive.writestr("README.txt","""VINNet v0.7 UA — local research only. Do not distribute.
Python 3.12, catboost 1.2.10, numpy 2.5.5 and pyarrow 23.0.1.
Run python ranker_v07.py --strict PREFIX replacing PREFIX with ten uppercase VIN characters.
Returns a make/model pair or null when unsupported. Position 9 is ignored.
The stricter threshold is exploratory. No guarantee for individual vehicles or other markets.
Source МВС України, Відомості про транспортні засоби та їх власників, CC BY.
https://data.gov.ua/dataset/0ffd8b75-0628-48cc-952a-9302f9799ec0
""")
    print(target,target.stat().st_size,sha(target))


if __name__=="__main__":
    build()
