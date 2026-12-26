from django.db import migrations


class Migration(migrations.Migration):
    """The labels now belong to rooms (0004 copied them)."""

    dependencies = [
        ('projects', '0004_rooms'),
    ]

    operations = [
        migrations.RemoveField(
            model_name='projectimage',
            name='hotspot_x',
        ),
        migrations.RemoveField(
            model_name='projectimage',
            name='hotspot_y',
        ),
    ]
