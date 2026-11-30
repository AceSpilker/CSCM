from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [("system", "0001_initial")]

    operations = [
        migrations.AddField(
            model_name="operationlog",
            name="biz_code",
            field=models.CharField(blank=True, default="", max_length=32, verbose_name="业务码（统一响应 code；0 / 空为成功）"),
        ),
    ]
