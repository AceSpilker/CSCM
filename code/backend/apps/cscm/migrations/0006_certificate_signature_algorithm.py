# Generated for CSCM：证书签名算法（x509 解析，docs/workflows.html PARSE 步骤元数据）

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('cscm', '0005_server_error_message'),
    ]

    operations = [
        migrations.AddField(
            model_name='certificate',
            name='signature_algorithm',
            field=models.CharField(blank=True, default='', max_length=64, verbose_name='签名算法（x509 解析）'),
        ),
    ]
