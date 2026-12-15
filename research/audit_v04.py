"""Scope-limited QA. No per-prefix output, holdout access or label fitting."""
import json
import duckdb
from .intake_v04 import BASE
from .ua_coverage import register_training


def audit(db):
    def one(sql):
        cursor = db.execute(sql)
        return dict(zip([d[0] for d in cursor.description], cursor.fetchall()[0]))
    stats = {}
    stats["wa"] = one("""SELECT sum(occurrences) AS records, count(distinct vin_1_10) AS vin10,
        count(distinct left(vin_1_10,3)) AS wmi, count(distinct left(vin_1_10,8)) AS families,
        count(distinct make) AS makes, count(distinct (make,model)) AS pairs,
        min(model_year) AS first_year,max(model_year) AS last_year,
        sum(occurrences) filter(where electric_range='0') AS zero_range,
        count(distinct left(vin_1_10,8)) filter(where family is null) AS absent_from_train
        FROM wa LEFT JOIN (SELECT DISTINCT family FROM usable) ON left(vin_1_10,8)=family""")
    stats["wa"]["multi_label_families"] = one("""SELECT count(*) AS n FROM
        (SELECT left(vin_1_10,8) FROM wa GROUP BY 1 HAVING count(distinct (make,model))>1)""")["n"]
    stats["ru"] = one("""SELECT sum(occurrences) AS records,count(distinct brand) AS brands,
        count(distinct model) AS labels, count(distinct year) AS year_labels,
        count(distinct category) AS categories FROM ru""")
    stats["ru"]["brands_with_multiple_models"] = one("""SELECT count(*) AS n FROM
        (SELECT brand FROM ru WHERE brand is not null GROUP BY brand HAVING count(distinct model)>1)""")["n"]
    stats["nl"] = one("""SELECT sum(occurrences) AS records, count(distinct merk) AS makes,
        count(distinct (merk,handelsbenaming)) AS pairs,
        count(distinct typegoedkeuringsnummer) AS approvals,
        count(*) filter(where typegoedkeuringsnummer IS NOT NULL) AS with_approval FROM nl""")
    stats["nl"]["new_tuples"] = one("""SELECT count(*) n FROM
        (SELECT * EXCLUDE(occurrences) FROM nl EXCEPT SELECT * FROM old_nl)""")["n"]
    stats["kz"] = dict(db.execute("""SELECT dimension,sum(try_cast(source_value AS BIGINT))
        FROM kz WHERE region='Республика Казахстан' GROUP BY dimension""").fetchall())
    if len(stats["kz"]) != 4 or len(set(stats["kz"].values())) != 1:
        raise ValueError("National totals disagree")
    stats["sales"] = one("""SELECT count(distinct vin10) AS vin10,
        count(distinct left(vin10,8)) filter(where family is null) as absent_from_train,
        count(distinct (make, model)) AS raw_pairs FROM sales
        LEFT JOIN (SELECT DISTINCT family FROM usable) ON left(vin10,8)=family""")
    stats["prefix_union"] = one("""WITH joint AS (
        SELECT vin10 AS prefix FROM sales UNION SELECT vin_1_10 FROM wa)
        SELECT count(*) AS vin10, count(distinct left(prefix,8)) AS families,
        count(distinct left(prefix,8)) filter(where family is null) AS absent_from_train,
        count(distinct left(prefix,3)) AS wmi FROM joint
        LEFT JOIN (SELECT DISTINCT family FROM usable) ON left(prefix,8)=family""")
    stats["sales"]["conflicting_pairs"] = one("""SELECT count(*) n FROM
        (SELECT vin10 FROM sales WHERE make IS NOT NULL AND model IS NOT NULL
        GROUP BY vin10 HAVING count(distinct (upper(make),upper(model)))>1)""")["n"]
    return stats


if __name__ == "__main__":
    with duckdb.connect(config={"threads": 4, "memory_limit": "12GB"}) as db:
        for name in ["ru","wa","nl","kz","sales"]:
            db.read_parquet(str(BASE / (name+".parquet"))).create_view(name)
        db.execute("""CREATE VIEW old_nl AS SELECT * FROM read_csv('data/raw/nl.csv',
            header=true,all_varchar=true)""")
        register_training(db)
        print(json.dumps(audit(db),indent=2))
