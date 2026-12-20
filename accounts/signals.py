
from django.db.models.signals import post_save
from django.dispatch import receiver
from .models import User, CustomerCoinAccount


@receiver(post_save, sender=User)
def create_customer_coin_account(sender, instance, created, **kwargs):

    if created and instance.user_type == 'customer':
        CustomerCoinAccount.objects.create(
            customer=instance,
            balance=0
        )
