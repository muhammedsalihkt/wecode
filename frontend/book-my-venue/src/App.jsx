import 'leaflet/dist/leaflet.css';
import { useState } from 'react'
import './App.css'
import RegisterPage from './pages/customer/auth/RegisterPage'
import { Route, Routes } from 'react-router-dom'
import LoginPage from './pages/customer/auth/LoginPage'
import HomePage from './pages/customer/home/Homepage'
import VenueSearchList from './features/venue/VenueSearchList'
import VenueDetail from './features/venue/VenueDetails';
import CustomerProfilePage from './pages/customer/profile/CustomerProfile';
import ApplyVenuePage from './pages/customer/profile/ApplyVenuePage';
import OwnerLayout from './pages/ownerpanel/OwnerLayout';
import DashboardHome from './pages/ownerpanel/DashboardHome';
import VenueList from './pages/ownerpanel/VenueList';
import VenueCreate from './pages/ownerpanel/VenueCreate';
import VenueUnitManagement from './pages/ownerpanel/VenueUnitManagement';
import VenueGalleryManagement from './pages/ownerpanel/VenueGalleryManagement';
import VenueEdit from './pages/ownerpanel/VenueEdit';
import BookingManagement from './pages/ownerpanel/BookingManagement';
import BookingDetail from './pages/customer/bookings/BookingDetail';
import MyBookings from './pages/customer/bookings/MyBookings';
import ProtectedRoute from './features/ProtectedRoute/ProtectedRoute';
import OwnerSettings from './pages/ownerpanel/OwnerSettings';

function App() {

  return (
    <>
      <Routes>
           <Route path='/register' element={<RegisterPage/> }></Route>
           <Route path='/login' element={<LoginPage/>}></Route>
           <Route path='/' element={<HomePage/>}></Route>
           <Route path='/venue' element={<VenueSearchList/>}></Route>
           <Route path='/venue-details/:id' element={<VenueDetail/>}></Route>
           <Route path='/customer-profile' element={<ProtectedRoute><CustomerProfilePage/></ProtectedRoute>}></Route>
           <Route path='/list-your-venue' element={<ProtectedRoute><ApplyVenuePage/></ProtectedRoute>}></Route>
           <Route path='/my-bookings' element={<ProtectedRoute><MyBookings/></ProtectedRoute>}></Route>
           <Route path='/my-bookings/:id' element={<ProtectedRoute><BookingDetail/></ProtectedRoute>}></Route>


           <Route path="/owner" element={<ProtectedRoute><OwnerLayout /></ProtectedRoute>}>
             <Route path="dashboard" element={<DashboardHome />} />
             <Route path="venues" element={<VenueList />} />
             <Route path="venues/create" element={<VenueCreate />} />
             <Route path="venues/:id/units" element={<VenueUnitManagement />} />
             <Route path="venues/:id/images" element={<VenueGalleryManagement />} />
             <Route path="venues/:id/edit" element={<VenueEdit />} />
             <Route path="bookings" element={<BookingManagement />} />
             <Route path="settings" element={<OwnerSettings />} />
              
           </Route>







      </Routes>
    </>
  )
}

export default App
