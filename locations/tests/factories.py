import factory

from locations.models import Area, District, Division


class DivisionFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Division

    code = factory.Sequence(lambda n: f"division-{n}")
    name = factory.Sequence(lambda n: f"Division {n}")
    bn_name = factory.Sequence(lambda n: f"বিভাগ {n}")


class DistrictFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = District

    division = factory.SubFactory(DivisionFactory)
    code = factory.Sequence(lambda n: f"district-{n}")
    name = factory.Sequence(lambda n: f"District {n}")
    bn_name = factory.Sequence(lambda n: f"জেলা {n}")


class AreaFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Area

    district = factory.SubFactory(DistrictFactory)
    code = factory.Sequence(lambda n: f"area-{n}")
    name = factory.Sequence(lambda n: f"Area {n}")
    bn_name = factory.Sequence(lambda n: f"এলাকা {n}")
