import { initializeApp } from 'firebase/app';
import { getFirestore } from 'firebase/firestore';

export const firebaseConfig = {
  projectId: 'manuza-works-2026',
  appId: '1:137080221431:web:7e9f0784094bc173396df2',
  storageBucket: 'manuza-works-2026.firebasestorage.app',
  apiKey: 'AIzaSyBf0apcbbk0HBsDE50gvqQON4uJdqCA820',
  authDomain: 'manuza-works-2026.firebaseapp.com',
  messagingSenderId: '137080221431',
};

export const firebaseApp = initializeApp(firebaseConfig);
export const db = getFirestore(firebaseApp);
