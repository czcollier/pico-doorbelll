// Import the functions you need from the SDKs you need
import { initializeApp } from "firebase/app";
import { getAnalytics } from "firebase/analytics";
// TODO: Add SDKs for Firebase products that you want to use
// https://firebase.google.com/docs/web/setup#available-libraries

// Your web app's Firebase configuration
// For Firebase JS SDK v7.20.0 and later, measurementId is optional
const firebaseConfig = {
  apiKey: "AIzaSyB5yVgT0eY02KS3XNY10cN24zKjxUBO3ZE",
  authDomain: "pico-doorbell.firebaseapp.com",
  projectId: "pico-doorbell",
  storageBucket: "pico-doorbell.firebasestorage.app",
  messagingSenderId: "455796405605",
  appId: "1:455796405605:web:9e5f62d712475fd800dd8c",
  measurementId: "G-JXSDV19ZJ3"
};

// Initialize Firebase
const app = initializeApp(firebaseConfig);
const analytics = getAnalytics(app);
