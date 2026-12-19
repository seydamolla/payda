import AsyncStorage from '@react-native-async-storage/async-storage';
import { OfflineDraftStore } from './offlineDraftCore';

export * from './offlineDraftCore';

export const offlineDraftStore = new OfflineDraftStore(AsyncStorage);
