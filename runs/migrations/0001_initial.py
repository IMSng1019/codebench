import django.db.models.deletion
import django.utils.timezone
import uuid
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ('core', '0001_initial'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='WorkerPulse',
            fields=[
                ('name', models.CharField(max_length=64, primary_key=True, serialize=False)),
                ('tick', models.DateTimeField(default=django.utils.timezone.now)),
                ('environments', models.JSONField(default=dict)),
                ('reason', models.CharField(blank=True, max_length=180)),
            ],
        ),
        migrations.CreateModel(
            name='Run',
            fields=[
                ('created_at', models.DateTimeField(default=django.utils.timezone.now)),
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('mode', models.CharField(max_length=20)),
                ('build', models.CharField(default='release', max_length=12)),
                ('target', models.CharField(max_length=64)),
                ('config', models.JSONField(default=dict)),
                ('state', models.CharField(default='queued', max_length=16)),
                ('done', models.PositiveIntegerField(default=0)),
                ('total', models.PositiveIntegerField(default=0)),
                ('verdict', models.CharField(blank=True, max_length=24)),
                ('message', models.CharField(blank=True, max_length=320)),
                ('result', models.JSONField(default=dict)),
                ('reserved_ms', models.PositiveIntegerField(default=0)),
                ('started_at', models.DateTimeField(null=True)),
                ('finished_at', models.DateTimeField(null=True)),
                ('updated_at', models.DateTimeField(default=django.utils.timezone.now)),
                ('token', models.UUIDField(editable=False, null=True)),
                ('previous', models.ForeignKey(null=True, on_delete=django.db.models.deletion.CASCADE, related_name='+', to='core.snapshot')),
                ('snapshot', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='runs', to='core.snapshot')),
                ('source', models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='replays', to='runs.run')),
                ('user', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to=settings.AUTH_USER_MODEL)),
            ],
        ),
        migrations.CreateModel(
            name='Regression',
            fields=[
                ('created_at', models.DateTimeField(default=django.utils.timezone.now)),
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('problem_id', models.CharField(max_length=240)),
                ('digest', models.CharField(max_length=64)),
                ('name', models.CharField(max_length=160)),
                ('input', models.TextField()),
                ('expected', models.TextField()),
                ('notes', models.CharField(blank=True, max_length=800)),
                ('provenance', models.JSONField(default=dict)),
                ('user', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to=settings.AUTH_USER_MODEL)),
                ('repaired', models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to='runs.run')),
                ('source', models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='regressions', to='runs.run')),
            ],
        ),
        migrations.CreateModel(
            name='Template',
            fields=[
                ('created_at', models.DateTimeField(default=django.utils.timezone.now)),
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('problem_id', models.CharField(max_length=240)),
                ('name', models.CharField(max_length=160)),
                ('target', models.CharField(max_length=64)),
                ('cases', models.JSONField(default=list)),
                ('example', models.JSONField(default=dict)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('latest', models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to='runs.run')),
                ('user', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to=settings.AUTH_USER_MODEL)),
                ('workspace', models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, to='core.workspace')),
            ],
        ),
        migrations.AddIndex(
            model_name='run',
            index=models.Index(fields=['user', '-created_at'], name='runs_run_user_id_65442f_idx'),
        ),
        migrations.AddIndex(
            model_name='run',
            index=models.Index(fields=['state', 'created_at'], name='runs_run_state_d66128_idx'),
        ),
        migrations.AddConstraint(
            model_name='run',
            constraint=models.UniqueConstraint(condition=models.Q(('token__isnull', False)), fields=('user', 'token'), name='private_run_idempotence'),
        ),
        migrations.AddConstraint(
            model_name='run',
            constraint=models.UniqueConstraint(condition=models.Q(('state__in', ['compiling', 'running', 'cancelling'])), fields=('user',), name='one_active_run_per_user'),
        ),
        migrations.AddConstraint(
            model_name='regression',
            constraint=models.UniqueConstraint(fields=('user', 'problem_id', 'digest'), name='private_regression'),
        ),
        migrations.AddConstraint(
            model_name='template',
            constraint=models.UniqueConstraint(fields=('user', 'problem_id', 'name'), name='private_template_suite'),
        ),
    ]
