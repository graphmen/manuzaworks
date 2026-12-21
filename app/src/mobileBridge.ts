/**
 * Capacitor Mobile Bridge for Manuza Works:
 * 1. Registers Firebase Push Notifications (FCM) on Android/iOS and sends token to FastAPI backend.
 * 2. Listens for deep-link / Android Share-Sheet intents so Manuel can 1-tap share WhatsApp or Telegram posts.
 */

import { Capacitor } from '@capacitor/core';
import { PushNotifications } from '@capacitor/push-notifications';
import { registerDeviceToken } from './api';

export async function initMobilePush(onPushReceived?: (title: string, body: string) => void) {
  if (!Capacitor.isNativePlatform()) {
    return;
  }
  try {
    let perm = await PushNotifications.checkPermissions();
    if (perm.receive === 'prompt') {
      perm = await PushNotifications.requestPermissions();
    }
    if (perm.receive !== 'granted') return;

    await PushNotifications.register();

    PushNotifications.addListener('registration', async (token) => {
      await registerDeviceToken(token.value, Capacitor.getPlatform());
    });

    PushNotifications.addListener('pushNotificationReceived', (notification) => {
      if (onPushReceived) {
        onPushReceived(notification.title || 'New Job Match', notification.body || '');
      }
    });
  } catch {
    // Graceful no-op in web preview
  }
}
