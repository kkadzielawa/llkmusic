from django.db import migrations


def seed_about_profile(apps, schema_editor):
    AboutProfile = apps.get_model('pages', 'AboutProfile')
    AboutProfile.objects.using(schema_editor.connection.alias).get_or_create(
        pk=1,
        defaults={
            'name': 'Konrad Kadzielawa',
            'biography': 'I’m Konrad Kadzielawa, a Chicago-based blues and jazz musician.',
            'musical_background': (
                'I started playing guitar at 14 and have been involved in a variety '
                'of ways with the Chicago blues scene.'
            ),
            'educational_philosophy': (
                'My approach starts with understanding why music works. We connect '
                'theory to listening and practical playing, then use that understanding '
                'to build musicianship, explore blues and jazz, improvise, and perform '
                'with more intention.'
            ),
            'instruments': 'Guitar\nPiano',
            'genres': 'Blues\nJazz',
            'youtube_profile_url': 'https://www.youtube.com/@llkmusicvideos',
            'instagram_profile_url': 'https://www.instagram.com/konradkadzielawa/',
            'linkedin_profile_url': 'https://www.linkedin.com/in/konradkadzielawa/',
            'other_profile_label': 'Twitter',
            'other_profile_url': 'https://twitter.com/kkadzielawa',
        },
    )


class Migration(migrations.Migration):

    dependencies = [
        ('pages', '0005_about_and_performance_portfolio'),
    ]

    operations = [
        migrations.RunPython(seed_about_profile, migrations.RunPython.noop),
    ]
