// utils/auth.js
export const isAuthenticated = () => {
  return !!sessionStorage.getItem("accessToken");
};

