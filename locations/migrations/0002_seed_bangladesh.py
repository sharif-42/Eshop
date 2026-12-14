import json
from pathlib import Path

from django.db import migrations

DATA_FILE = Path(__file__).resolve().parent.parent / "data" / "bd_locations.json"


def seed(apps, schema_editor):
    Division = apps.get_model("locations", "Division")
    District = apps.get_model("locations", "District")
    Area = apps.get_model("locations", "Area")
    data = json.loads(DATA_FILE.read_text(encoding="utf-8"))

    for division_data in data["divisions"]:
        division = Division.objects.create(
            code=division_data["code"], name=division_data["name"], bn_name=division_data["bn_name"],
        )
        for district_data in division_data["districts"]:
            district = District.objects.create(
                division=division, code=district_data["code"],
                name=district_data["name"], bn_name=district_data["bn_name"],
            )
            Area.objects.bulk_create([
                Area(district=district, code=area["code"], name=area["name"], bn_name=area["bn_name"], kind=area["kind"])
                for area in district_data["areas"]
            ])


def unseed(apps, schema_editor):
    for model in ("Area", "District", "Division"):
        apps.get_model("locations", model).objects.all().delete()


class Migration(migrations.Migration):
    dependencies = [("locations", "0001_initial")]

    operations = [migrations.RunPython(seed, unseed)]
