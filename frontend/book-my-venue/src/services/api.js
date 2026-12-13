import axios from 'axios';

// 1. Create an Axios instance
const api = axios.create({
  baseURL: 'http://127.0.0.1:8000/api/',
  headers: {
    'Content-Type': 'application/json',
  },
});

// 2. Request Interceptor
api.interceptors.request.use(
  (config) => {
    // Retrieve the token from sessionStorage
    const token = sessionStorage.getItem('accessToken');
    
    if (token) {
      config.headers['Authorization'] = `Bearer ${token}`;
    }

    // FIX 1: If we are sending files (FormData), delete the default JSON header.
    // Axios will automatically replace it with 'multipart/form-data' + the correct boundary.
    if (config.data instanceof FormData) {
      delete config.headers['Content-Type'];
    }

    return config;
  },
  (error) => {
    return Promise.reject(error);
  }
);

// 3. Response Interceptor
api.interceptors.response.use(
  (response) => {
    return response;
  },
  async (error) => {
    const originalRequest = error.config;

    if (error.response?.status === 401 && !originalRequest._retry) {
      originalRequest._retry = true;

      try {
        const refreshToken = sessionStorage.getItem('refreshToken');
        
        // FIX 2: Hardcode the full URL (or define it as a constant outside)
        // FIX 3: Change 'refreshToken' payload key to 'refresh' (Standard Django SimpleJWT)
        const refreshResponse = await axios.post('http://127.0.0.1:8000/api/auth/jwt/refresh/', {
          refresh: refreshToken, 
        });

        // FIX 4: Change 'accessToken' to 'access' (Standard Django SimpleJWT response)
        const newAccessToken = refreshResponse.data.access;

        // Save the new token
        sessionStorage.setItem('accessToken', newAccessToken);

        // Update the header of the original request and retry it
        originalRequest.headers['Authorization'] = `Bearer ${newAccessToken}`;
        return api(originalRequest);
        
      } catch (refreshError) {
        // If the refresh token is invalid/expired, clear the session
        sessionStorage.removeItem('accessToken');
        sessionStorage.removeItem('refreshToken');
        
        // Redirect to login page
        window.location.href = '/login';
        
        return Promise.reject(refreshError);
      }
    }

    return Promise.reject(error);
  }
);

export default api;