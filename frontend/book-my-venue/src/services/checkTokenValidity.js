import axios from 'axios';
import api from './api'
 export const checkTokenValidity = async () => {
  const refreshToken = sessionStorage.getItem("refreshToken");

  // Immediate frontend rejection if token doesn't even exist
  if (!refreshToken) {
    return false; 
  }

  try {
    // Send the token to the DRF verification endpoint
    const response = await api.post('auth/jwt/token/verify/', {
      token: refreshToken
    });
    
    // If the request succeeds (200 OK), the token is valid
    console.log("Token verified successfully by the backend.");
    return true;
    
  } catch (error) {
    // If the request fails (401 Unauthorized), the token is dead
    console.error("Token rejected by the backend:", error.response?.data?.detail);
    
    // Proactively clear the dead token from storage
    sessionStorage.removeItem("accessToken");
    sessionStorage.removeItem("refreshToken");
    
    return false;
  }
};