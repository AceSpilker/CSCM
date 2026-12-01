# Generated for CSCM：业务服务器 HTTPS 健康检查端口（容器化 nginx 常用非标准端口）

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('cscm', '0006_certificate_signature_algorithm'),
    ]

    operations = [
        migrations.AddField(
            model_name='server',
            name='https_port',
            field=models.IntegerField(default=443, verbose_name='HTTPS 端口（健康检查探测用；非 443 需在此填写）'),
        ),
    ]
