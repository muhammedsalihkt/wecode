import React, { useState, useEffect } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { Swiper, SwiperSlide } from 'swiper/react';
import { Navigation, Pagination, Autoplay } from 'swiper/modules';
import { 
  MapPin, Star, CheckCircle2, ChevronRight, Loader2,
  Wind, Utensils, Car, Wifi, Mic, Zap, Users, AlertCircle
} from 'lucide-react';

import 'swiper/css';
import 'swiper/css/navigation';
import 'swiper/css/pagination';

import api from '../../services/api';
import Navbar from '../../components/navbar/Navbar'; // Update path if needed
import Footer from '../../components/footer/Footer'; // Update path if needed

// Helper to format "14:00" into "02:00 PM"
const formatTime = (timeStr) => {
  if (!timeStr) return '';
  const [hours, minutes] = timeStr.split(':');
  const d = new Date();
  d.setHours(hours, minutes);
  return d.toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit' });
};

// Helper to calculate duration between two "HH:MM" strings
const calculateDuration = (startStr, endStr) => {
  if (!startStr || !endStr) return '';
  const [startH, startM] = startStr.split(':').map(Number);
  const [endH, endM] = endStr.split(':').map(Number);
  
  const diffMins = (endH * 60 + endM) - (startH * 60 + startM);
  
  const hours = Math.floor(diffMins / 60);
  const mins = diffMins % 60;
  
  return `${hours > 0 ? `${hours} hr ` : ''}${mins > 0 ? `${mins} min` : ''}`.trim();
};

// Helper to load Razorpay SDK dynamically
const loadRazorpay = () => {
  return new Promise((resolve) => {
    const script = document.createElement('script');
    script.src = 'https://checkout.razorpay.com/v1/checkout.js';
    script.onload = () => resolve(true);
    script.onerror = () => resolve(false);
    document.body.appendChild(script);
  });
};

const VenueDetail = () => {
  const { id } = useParams();
  const navigate = useNavigate();

  const [venue, setVenue] = useState(null);
  const [venueActiveUnit, setVenueActiveUnit] = useState([]);
  const [loading, setLoading] = useState(true);

  const [selectedUnit, setSelectedUnit] = useState(null);
  const [selectedDate, setSelectedDate] = useState(new Date().toISOString().split('T')[0]);
  const [availableSlots, setAvailableSlots] = useState([]);
  const [bookingMode, setBookingMode] = useState('');
  const [isFullDayAvailable, setIsFullDayAvailable] = useState(false);
  
  // FIXED_SLOT specific
  const [selectedSlot, setSelectedSlot] = useState(null); 
  
  // HOURLY specific
  const [selectedStartTime, setSelectedStartTime] = useState(null);
  const [selectedEndTime, setSelectedEndTime] = useState(null);
  
  // Cache statuses of dates for the Full Day calendar color logic
  const [dateStatuses, setDateStatuses] = useState({});
  
  const [isCheckingSlots, setIsCheckingSlots] = useState(false);
  const [bookingLoading, setBookingLoading] = useState(false); 

  // --- REFRESH AND AUTO-SEEK TRIGGERS ---
  const [refreshTrigger, setRefreshTrigger] = useState(0);
  const [autoSeekDate, setAutoSeekDate] = useState(true);
  const [seekAttempts, setSeekAttempts] = useState(0);

  // full day unit op time
  const [fullDayUnitOpening_time, setFullDayUnitOpening_time] = useState('09:00:00');
  const [fullDayUnitClosing_time, setFullDayUnitClosing_time] = useState('16:00:00');

  const getUnitOptime = () => {
    const getDayName = (dateString) => {
      const days = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
      const date = new Date(dateString);
      return days[date.getDay()];
    };
    const daysNumber = {
      "Monday": 0, "Tuesday": 1, "Wednesday": 2, "Thursday": 3,
      "Friday": 4, "Saturday": 5, "Sunday": 6,
    };
    
    const unitOperatingTime = selectedUnit?.operating_hours?.[daysNumber[getDayName(selectedDate)]];
    
    if (selectedUnit?.booking_policy?.booking_mode === 'FULL_DAY' && unitOperatingTime) {
      setFullDayUnitOpening_time(unitOperatingTime.opening_time);
      setFullDayUnitClosing_time(unitOperatingTime.closing_time);
    }
  };

  useEffect(() => {
    const fetchVenue = async () => {
      try {
        const response = await api.get(`venue/${id}`);
        setVenue(response.data);
        if (response.data.units?.length > 0) {
          const activeUnit = response.data.units.filter((unit) => unit.status === 'ACTIVE');
          setVenueActiveUnit(activeUnit);
          if (activeUnit.length > 0) {
            setSelectedUnit(activeUnit[0]);
          }
        }
      } catch (error) {
        console.error('Error fetching venue:', error);
      } finally {
        setLoading(false);
      }
    };
    fetchVenue();
  }, [id]);

  // Main exact-day availability fetcher & Auto-Seeker
  useEffect(() => {
    if (!selectedUnit || !selectedDate) return;

    const fetchAvailability = async () => {
      setIsCheckingSlots(true);
      try {
        const response = await api.get(`booking/calendar/?venue_unit=${selectedUnit.id}&date=${selectedDate}`);
        const data = response.data;
        
        setBookingMode(data.mode);
        setSelectedSlot(null); 
        setSelectedStartTime(null);
        setSelectedEndTime(null);

        let isDayFullyBooked = false;

        if (data.mode === 'FULL_DAY') {
          setIsFullDayAvailable(data.available);
          setDateStatuses(prev => ({
            ...prev,
            [selectedDate]: data.available ? 'available' : 'booked'
          }));
          
          isDayFullyBooked = !data.available;
        } else {
          const now = new Date();
          const todayStr = new Date(now.getTime() - (now.getTimezoneOffset() * 60000)).toISOString().split('T')[0];
          const isToday = selectedDate === todayStr;
          
          const currentHours = String(now.getHours()).padStart(2, '0');
          const currentMinutes = String(now.getMinutes()).padStart(2, '0');
          const currentTimeStr = `${currentHours}:${currentMinutes}`;

          const adjustedSlots = (data.slots || []).map(slot => ({
            ...slot,
            available: slot.available && !(isToday && slot.start <= currentTimeStr)
          }));
          
          setAvailableSlots(adjustedSlots);
          
          // Check if all array slots are unavailable
          isDayFullyBooked = adjustedSlots.length === 0 || adjustedSlots.every(slot => !slot.available);
        }

        // --- AUTO-ADVANCE LOGIC ---
        if (autoSeekDate && isDayFullyBooked && seekAttempts < 14) {
          const nextDate = new Date(selectedDate);
          nextDate.setDate(nextDate.getDate() + 1);
          const nextDateStr = nextDate.toISOString().split('T')[0];
          
          setSeekAttempts(prev => prev + 1);
          setSelectedDate(nextDateStr);
        } else {
          // Stop seeking if we found an open day or maxed out attempts
          setAutoSeekDate(false);
          setSeekAttempts(0);
        }

      } catch (error) {
        console.error('Error fetching calendar:', error);
      } finally {
        setIsCheckingSlots(false);
      }
    };

    fetchAvailability();
    getUnitOptime();
  }, [selectedUnit, selectedDate, refreshTrigger]);

  // Bulk fetcher for 90 days (Full Day UI)
  useEffect(() => {
    if (bookingMode === 'FULL_DAY' && selectedUnit) {
      const fetchBulkStatuses = async () => {
        const today = new Date();
        const startStr = new Date(today.getTime() - (today.getTimezoneOffset() * 60000)).toISOString().split('T')[0];
        
        const endDate = new Date(today);
        endDate.setDate(today.getDate() + 90);
        const endStr = new Date(endDate.getTime() - (endDate.getTimezoneOffset() * 60000)).toISOString().split('T')[0];

        try {
          const response = await api.get(
            `booking/calendar/bulk/?venue_unit=${selectedUnit.id}&start_date=${startStr}&end_date=${endStr}`
          );
          setDateStatuses(response.data.statuses);
        } catch (error) {
          console.error('Error fetching bulk calendar:', error);
        }
      };

      fetchBulkStatuses();
      getUnitOptime();
    }
  }, [bookingMode, selectedUnit, refreshTrigger]);


  const handleBlockClick = (slot) => {
    if (!selectedStartTime || (selectedStartTime && selectedEndTime)) {
      setSelectedStartTime(slot.start);
      setSelectedEndTime(null);
    } else {
      const proposedStart = selectedStartTime;
      const proposedEnd = slot.end;

      if (proposedEnd <= proposedStart) {
        setSelectedStartTime(slot.start);
        setSelectedEndTime(null);
        return;
      }

      const isRangeValid = availableSlots.every(s => {
        if (s.start >= proposedStart && s.end <= proposedEnd) {
          return s.available;
        }
        return true;
      });

      if (isRangeValid) {
        setSelectedEndTime(proposedEnd);
      } else {
        setSelectedStartTime(slot.start);
        setSelectedEndTime(null);
      }
    }
  };

  const getPricingDetails = () => {
    if (!selectedUnit) return { base: 0, deposit: 0, advance: 0, total: 0, isValid: false };
    
    const p = selectedUnit.pricing;
    let calculatedBase = Number(p.base_price);
    let isValid = false;

    if (bookingMode === 'FULL_DAY') {
      isValid = isFullDayAvailable;
    } else if (bookingMode === 'FIXED_SLOT') {
      isValid = selectedSlot !== null;
    } else if (bookingMode === 'HOURLY') {
      if (selectedStartTime && selectedEndTime) {
        const startIndex = availableSlots.findIndex(s => s.start === selectedStartTime);
        const endIndex = availableSlots.findIndex(s => s.end === selectedEndTime);
        
        if (startIndex !== -1 && endIndex !== -1) {
          const blocks = (endIndex - startIndex) + 1;
          calculatedBase = calculatedBase * blocks;
          isValid = true;
        } else {
          calculatedBase = 0;
        }
      } else {
        calculatedBase = 0;
      }
    }

    const deposit = Number(p.security_deposit);
    const total = calculatedBase + deposit;
    const advance = total * (Number(p.advance_payment_percentage) / 100);

    return { base: calculatedBase, deposit, advance, total, isValid };
  };

  const pricingDetails = getPricingDetails();

  const handleCheckout = async () => {
    if (!pricingDetails.isValid) {
      alert("Please select a valid time slot!");
      return;
    }

    setBookingLoading(true);

    try {
      let startDatetime, endDatetime;
      
      if (bookingMode === 'FULL_DAY') {
        startDatetime = `${selectedDate}T${fullDayUnitOpening_time}`;
        endDatetime = `${selectedDate}T${fullDayUnitClosing_time}`;
      } else if (bookingMode === 'HOURLY') {
        startDatetime = `${selectedDate}T${selectedStartTime}:00`;
        endDatetime = `${selectedDate}T${selectedEndTime}:00`;
      } else {
        startDatetime = `${selectedDate}T${selectedSlot.start}:00`;
        endDatetime = `${selectedDate}T${selectedSlot.end}:00`;
      }

      const holdResponse = await api.post('booking/create-hold/', {
        venue_unit: selectedUnit.id,
        start_datetime: startDatetime,
        end_datetime: endDatetime,
      });
      const bookingHoldId = holdResponse.data.booking_hold_id;

      const orderResponse = await api.post('booking/payment/create-order/', {
        booking_hold_id: bookingHoldId,
      });
      const orderData = orderResponse.data;

      const isRazorpayLoaded = await loadRazorpay();
      if (!isRazorpayLoaded) {
        alert('Razorpay SDK failed to load. Check your internet connection.');
        setBookingLoading(false);
        return;
      }

      const options = {
        key: orderData.key,
        amount: orderData.amount,
        currency: orderData.currency,
        name: 'BookMyVenue',
        description: `Advance Payment for ${selectedUnit.name}`,
        order_id: orderData.razorpay_order_id,
        handler: async function (response) {
          try {
            await api.post('booking/payment/verify/', {
              payment_id: orderData.payment_id,
              booking_hold_id: bookingHoldId,
              razorpay_order_id: response.razorpay_order_id,
              razorpay_payment_id: response.razorpay_payment_id,
              razorpay_signature: response.razorpay_signature,
            });
            
            alert('Booking Confirmed Successfully!');
            
            // --- SUCCESS: FORCE CALENDAR RELOAD AND AUTO-SEEK ---
            setAutoSeekDate(true);
            setSeekAttempts(0);
            setRefreshTrigger(prev => prev + 1);
            setSelectedSlot(null);
            setSelectedStartTime(null);
            setSelectedEndTime(null);
            
          } catch (verificationError) {
            console.error('Verification Error:', verificationError);
            alert('Payment verification failed! Please contact support if money was deducted.');
          }
        },
        theme: {
          color: '#DB2777',
        },
      };

      const paymentObject = new window.Razorpay(options);
      
      // --- FAILED: PUSH THEM OFF THE HELD SLOT ---
      paymentObject.on('payment.failed', function (response) {
        alert(`Payment failed: ${response.error.description}`);
        setAutoSeekDate(true);
        setSeekAttempts(0);
        setRefreshTrigger(prev => prev + 1); 
      });
      
      paymentObject.open();

    } catch (error) {
      console.error('Checkout Error:', error);
      alert(error.response?.data?.detail || error.response?.data?.message || 'An error occurred during checkout. Please try again.');
    } finally {
      setBookingLoading(false); 
      setAutoSeekDate(true);
        setSeekAttempts(0);
        setRefreshTrigger(prev => prev + 1); 
    }
  };

  const renderCalendarMonth = (offsetMonths) => {
    const today = new Date();
    const todayStr = new Date(today.getTime() - (today.getTimezoneOffset() * 60000)).toISOString().split('T')[0];

    const targetMonth = new Date(today.getFullYear(), today.getMonth() + offsetMonths, 1);
    const month = targetMonth.getMonth();
    const year = targetMonth.getFullYear();
    const monthName = targetMonth.toLocaleString('en-US', { month: 'long' });

    const firstDay = new Date(year, month, 1).getDay();
    const daysInMonth = new Date(year, month + 1, 0).getDate();

    const daysOfWeek = ['Su', 'Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa'];

    return (
      <div key={monthName} className="mb-6">
        <h4 className="text-sm font-bold mb-3 text-center uppercase tracking-wider text-slate-900 dark:text-white">
          {monthName} {year}
        </h4>
        <div className="grid grid-cols-7 gap-1 text-center mb-2">
          {daysOfWeek.map(day => (
            <div key={day} className="text-[10px] font-bold uppercase text-slate-500 dark:text-slate-400">{day}</div>
          ))}
        </div>
        <div className="grid grid-cols-7 gap-1">
          {Array.from({ length: firstDay }).map((_, i) => (
            <div key={`blank-${i}`} />
          ))}
          {Array.from({ length: daysInMonth }).map((_, i) => {
            const dateNum = i + 1;
            const dStr = `${year}-${String(month + 1).padStart(2, '0')}-${String(dateNum).padStart(2, '0')}`;
            const isPast = dStr < todayStr;
            const isSelected = selectedDate === dStr;
            
            const status = dateStatuses[dStr];

            let buttonStyles = "aspect-square flex items-center justify-center rounded-lg text-sm font-semibold transition-all duration-300 border ";

            if (isPast) {
              buttonStyles += "opacity-30 cursor-not-allowed border-transparent text-slate-500 dark:text-slate-400";
            } else if (isSelected) {
              buttonStyles += "bg-pink-600 text-white shadow-md shadow-pink-600/30 ring-2 ring-pink-600 ring-offset-2 ring-offset-white dark:ring-offset-slate-900 border-transparent";
            } else if (status === 'available') {
              buttonStyles += "border-green-500/50 bg-green-500/10 hover:bg-green-500/20 text-green-700 dark:text-green-400";
            } else if (status === 'booked' || status === 'blocked') {
              buttonStyles += "opacity-50 line-through cursor-not-allowed bg-slate-200 text-slate-400 dark:bg-slate-800 dark:text-slate-500 border-transparent";
            } else {
              buttonStyles += "border-transparent hover:border-pink-600 text-slate-900 dark:text-white hover:bg-slate-100 dark:hover:bg-slate-800";
            }

            return (
              <button
                key={dStr}
                disabled={isPast || status === 'booked' || status === 'blocked'}
                onClick={() => {
                  setAutoSeekDate(false); // Let user manually select dead days if they want
                  setSelectedDate(dStr);
                }}
                className={buttonStyles}
              >
                {dateNum}
              </button>
            );
          })}
        </div>
      </div>
    );
  };

  if (loading) return (
    <div className="min-h-screen flex items-center justify-center bg-slate-50 dark:bg-slate-950 text-pink-600">
      <Loader2 className="animate-spin mr-2" /> Loading...
    </div>
  );
  
  if (!venue) return null;

  return (
    <div className="min-h-screen font-['Inter',_sans-serif] transition-colors duration-300 bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-white flex flex-col">
      <style>{`
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
      `}</style>

      <Navbar />

      <main className="flex-grow max-w-7xl mx-auto w-full p-4 md:p-8 pt-8">
        
        {/* IMAGE GRID */}
        <section className="mb-10 rounded-2xl overflow-hidden shadow-2xl relative h-[400px] md:h-[500px]">
          {venue.images.length >= 3 ? (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 h-full">
              <div className="h-full">
                <img src={venue.images[0].image} alt="Main" className="w-full h-full object-cover rounded-l-2xl hover:scale-[1.02] transition-transform duration-300" />
              </div>
              <div className="grid grid-rows-2 gap-4 h-full">
                <div className="overflow-hidden rounded-tr-2xl">
                  <img src={venue.images[1].image} alt="Sub 1" className="w-full h-full object-cover hover:scale-[1.02] transition-transform duration-300" />
                </div>
                <div className="relative h-full overflow-hidden rounded-br-2xl">
                  <img src={venue.images[2].image} alt="Sub 2" className="w-full h-full object-cover hover:scale-[1.02] transition-transform duration-300" />
                  <button className="absolute bottom-4 right-4 bg-slate-900/80 dark:bg-slate-950/80 backdrop-blur-sm px-4 py-2 rounded-lg text-sm font-medium text-white border border-white/10 hover:bg-slate-900 transition-colors">
                    📸 Show all photos
                  </button>
                </div>
              </div>
            </div>
          ) : (
            <Swiper modules={[Navigation, Pagination]} navigation pagination={{ clickable: true }} className="h-full">
              {venue.images.map(img => (
                <SwiperSlide key={img.id}>
                  <img src={img.image} className="w-full h-full object-cover" />
                </SwiperSlide>
              ))}
            </Swiper>
          )}
        </section>

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-12">
          
          {/* --- LEFT COLUMN: VENUE DETAILS --- */}
          <div className="lg:col-span-8 space-y-12">
            
            <div className="space-y-4">
              <div className="flex items-center gap-4">
                <span className="px-3 py-1 rounded-full border border-slate-200 dark:border-white/10 text-xs font-semibold tracking-wider uppercase text-slate-500 dark:text-slate-400">
                  PREMIUM VENUE
                </span>
                <div className="flex items-center gap-1 text-pink-600 text-sm font-bold">
                  <Star size={16} className="fill-pink-600" /> {venue.average_rating} ({venue.total_reviews} Reviews)
                </div>
              </div>
              
              <h1 className="text-4xl md:text-5xl font-bold tracking-tight leading-tight">
                {venue.name}
              </h1>
              
              <p className="flex items-center gap-2 text-slate-600 dark:text-slate-400">
                <MapPin size={18} className="text-pink-600 shrink-0" /> 
                {venue.address_line_1}, {venue.city}, {venue.state} {venue.postal_code}
              </p>
            </div>

            <section>
              <h2 className="text-2xl font-bold mb-6">Premium Amenities</h2>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                {venue.amenities.map((amenity, idx) => {
                  const icons = [<Wind size={20}/>, <Utensils size={20}/>, <Car size={20}/>, <Wifi size={20}/>, <Mic size={20}/>, <Zap size={20}/>];
                  return (
                    <div key={idx} className="flex items-center gap-4 p-4 rounded-xl border transition-colors bg-white border-slate-200 dark:bg-slate-900 dark:border-white/10">
                      <div className="text-pink-600">
                        {icons[idx % icons.length]}
                      </div>
                      <span className="font-medium text-slate-800 dark:text-slate-200">{amenity}</span>
                    </div>
                  );
                })}
              </div>
            </section>

            <section>
              <h2 className="text-2xl font-bold mb-4">About the Venue</h2>
              <div className="leading-relaxed space-y-4 text-[15px] text-slate-600 dark:text-slate-400">
                <p className="whitespace-pre-line">{venue.description}</p>
              </div>
            </section>

            <section className="grid grid-cols-1 md:grid-cols-2 gap-10">
              <div>
                <h2 className="text-xl font-bold mb-6 flex items-center gap-2">
                  <Users className="text-pink-600" size={24} /> Capacity
                </h2>
                <div className="space-y-3">
                  {venue.units.map(unit => (
                    <div key={unit.id} className="flex justify-between items-center text-sm">
                      <span className="text-slate-600 dark:text-slate-400">{unit.name}:</span>
                      <span className="font-bold">{unit.capacity} Guests</span>
                    </div>
                  ))}
                </div>
              </div>
              
              <div>
                <h2 className="text-xl font-bold mb-6 flex items-center gap-2">
                  <AlertCircle className="text-pink-600" size={24} /> Venue Rules
                </h2>
                <ul className="space-y-3">
                  {venue.rules.map(rule => (
                    <li key={rule.id} className="flex items-start gap-3 text-sm text-slate-600 dark:text-slate-400">
                      <div className="mt-1 w-1.5 h-1.5 rounded-full bg-pink-600 shrink-0"></div>
                      <span><strong className="text-slate-900 dark:text-white">{rule.title}</strong>: {rule.description}</span>
                    </li>
                  ))}
                </ul>
              </div>
            </section>

            <section>
              <h2 className="text-2xl font-bold mb-6">Location</h2>
              <div className="h-80 w-full rounded-2xl overflow-hidden relative border border-slate-200 dark:border-white/10">
                <iframe
                  width="100%"
                  height="100%"
                  className="absolute inset-0 dark:[filter:invert(90%)_hue-rotate(180deg)_brightness(80%)_contrast(120%)]"
                  loading="lazy"
                  allowFullScreen
                  src={`https://maps.google.com/maps?q=${venue.latitude},${venue.longitude}&z=15&output=embed`}
                ></iframe>
                <div className="absolute inset-0 pointer-events-none flex items-center justify-center mb-10">
                   <div className="bg-pink-600 p-2 rounded-full shadow-lg shadow-pink-500/50">
                     <MapPin size={24} className="text-white" />
                   </div>
                </div>
              </div>
            </section>

          </div>

          {/* --- RIGHT COLUMN: BOOKING WIDGET --- */}
          {venueActiveUnit.length > 0 ? (
            <div className="lg:col-span-4">
            <aside className="sticky top-24 p-6 rounded-3xl border shadow-2xl bg-white border-slate-200 dark:bg-slate-900 dark:border-white/10 transition-colors">
              
              <h3 className="text-2xl font-bold mb-6 text-center">Book Your Slot</h3>
              
              <div className="mb-6">
                <label className="block text-sm font-bold mb-2 uppercase tracking-wider text-slate-500 dark:text-slate-400">1. Select Unit</label>
                <select 
                  className="w-full border rounded-xl p-3 cursor-pointer outline-none focus:ring-2 focus:ring-pink-600 transition-colors bg-slate-50 border-slate-200 text-slate-900 dark:bg-slate-800 dark:border-white/10 dark:text-white"
                  value={selectedUnit?.id || ''}
                  onChange={(e) => {
                    // Turn auto-seek back on and reset date to today when changing units
                    setAutoSeekDate(true);
                    setSeekAttempts(0);
                    setSelectedDate(new Date().toISOString().split('T')[0]);
                    setSelectedUnit(venueActiveUnit.find(u => u.id === e.target.value));
                  }}
                >
                  {venueActiveUnit.map(unit => (
                    <option key={unit.id} value={unit.id}>{unit.name} (Max: {unit.capacity} pax)</option>
                  ))}
                </select>
              </div>

              {/* 2. Select Date (CALENDAR VIEW OR SCROLLER) */}
              <div className="mb-6">
                <label className="block text-sm font-bold mb-2 uppercase tracking-wider text-slate-500 dark:text-slate-400">2. Select Date</label>
                
                {bookingMode === 'FULL_DAY' ? (
                  /* --- 3-MONTH CALENDAR FOR FULL_DAY --- */
                  <>
                    <div className="flex justify-center gap-4 text-[11px] font-bold mb-4 p-2 rounded-lg bg-slate-100 text-slate-500 dark:bg-slate-800 dark:text-slate-400 transition-colors">
                      <div className="flex items-center gap-1">
                        <span className="w-3 h-3 rounded-sm border border-green-500 bg-green-500/10"></span> Available
                      </div>
                      <div className="flex items-center gap-1">
                        <span className="w-3 h-3 rounded-sm bg-pink-600"></span> Selected
                      </div>
                      <div className="flex items-center gap-1">
                        <span className="w-3 h-3 rounded-sm bg-slate-200 dark:bg-slate-950 border dark:border-white/10"></span> Booked
                      </div>
                    </div>

                    <div className="p-4 rounded-xl border max-h-[420px] overflow-y-auto [&::-webkit-scrollbar]:hidden [-ms-overflow-style:none] [scrollbar-width:none] bg-white border-slate-200 dark:bg-slate-950/50 dark:border-white/5 transition-colors">
                      {renderCalendarMonth(0)}
                      {renderCalendarMonth(1)}
                      {renderCalendarMonth(2)}
                    </div>
                  </>
                ) : (
                  /* --- ORIGINAL SCROLLER FOR HOURLY/FIXED_SLOT --- */
                  <div className="flex gap-3 overflow-x-auto pb-2 [&::-webkit-scrollbar]:hidden [-ms-overflow-style:none] [scrollbar-width:none] snap-x">
                    {[...Array(14)].map((_, i) => {
                      const d = new Date(); 
                      d.setDate(d.getDate() + i);
                      const dStr = d.toISOString().split('T')[0];
                      const dayName = d.toLocaleDateString('en-US', { weekday: 'short' });
                      const dateNum = d.getDate();
                      
                      const isSelected = selectedDate === dStr;

                      return (
                        <button 
                          key={i} 
                          onClick={() => {
                            setAutoSeekDate(false); // User overrides auto-seeker
                            setSelectedDate(dStr);
                          }} 
                          className={`min-w-[70px] snap-center flex flex-col items-center justify-center p-3 rounded-2xl border transition-all ${
                            isSelected 
                              ? 'bg-pink-600 border-pink-600 text-white shadow-lg shadow-pink-500/30' 
                              : 'bg-white border-slate-200 hover:border-pink-600 dark:bg-slate-900 dark:border-white/10 dark:hover:border-pink-600'
                          }`}
                        >
                          <span className={`text-xs font-bold uppercase ${isSelected ? 'text-pink-200' : 'text-slate-500 dark:text-slate-400'}`}>{dayName}</span>
                          <span className="text-2xl font-black">{dateNum}</span>
                        </button>
                      );
                    })}
                  </div>
                )}
              </div>

              {/* 3. Slot Picker (HIDDEN ENTIRELY IF FULL DAY) */}
              {bookingMode !== 'FULL_DAY' && (
                <div className="mb-8 min-h-[120px]">
                  <label className="block text-sm font-bold mb-2 uppercase tracking-wider text-slate-500 dark:text-slate-400">
                    3. Select Time {bookingMode ? `(${bookingMode.replace('_', ' ')})` : ''}
                  </label>
                  
                  {/* --- UNIFIED VISUAL LEGEND (For Hourly & Fixed Slot) --- */}
                  <div className="flex justify-center gap-4 text-xs font-semibold mb-4 p-2 rounded-lg bg-slate-100 text-slate-500 dark:bg-slate-800 dark:text-slate-400 transition-colors">
                    <div className="flex items-center gap-1.5">
                      <span className="w-3 h-3 rounded-sm border border-green-500 bg-green-500/10"></span> Available
                    </div>
                    <div className="flex items-center gap-1.5">
                      <span className="w-3 h-3 rounded-sm bg-pink-600"></span> Selected
                    </div>
                    <div className="flex items-center gap-1.5">
                      <span className="w-3 h-3 rounded-sm bg-slate-200 dark:bg-slate-950 border dark:border-white/10"></span> Booked
                    </div>
                  </div>

                  {isCheckingSlots ? (
                    <div className="flex justify-center py-8">
                      <Loader2 className="animate-spin text-pink-600 w-8 h-8" />
                    </div>
                  ) : availableSlots.length === 0 ? (
                    <p className="text-center text-sm py-4 text-slate-500 dark:text-slate-400">Venue is closed on this date.</p>
                  ) : (
                    <>
                      {/* --- HOURLY MODE: SEGMENTED BLOCKS UI --- */}
                      {bookingMode === 'HOURLY' && (
                        <div className="space-y-4">
                          <div className="flex justify-between text-[10px] font-bold text-slate-500 mb-1 px-1">
                             <span>{formatTime(availableSlots[0]?.start)}</span>
                             <span>{formatTime(availableSlots[availableSlots.length - 1]?.end)}</span>
                          </div>

                          <div className="flex h-14 w-full rounded-xl border border-slate-200 dark:border-white/10 transition-colors">
                            {availableSlots.map((slot, idx) => {
                              const isSelected = selectedStartTime && selectedEndTime && slot.start >= selectedStartTime && slot.end <= selectedEndTime;
                              const isStartPoint = selectedStartTime === slot.start && !selectedEndTime;

                              let bgClass = "bg-white dark:bg-slate-950 hover:bg-slate-100 dark:hover:bg-slate-800";
                              if (!slot.available) bgClass = "bg-slate-200 dark:bg-slate-800 cursor-not-allowed opacity-60";
                              if (isSelected) bgClass = "bg-pink-600 text-white";
                              if (isStartPoint) bgClass = "bg-pink-600/40 animate-pulse";

                              return (
                                <div 
                                  key={idx} 
                                  onClick={() => slot.available && handleBlockClick(slot)}
                                  className={`flex-1 border-r last:border-0 first:rounded-l-xl last:rounded-r-xl cursor-pointer transition-colors relative group ${bgClass} border-slate-100 dark:border-white/5`}
                                >
                                  {/* Hover Tooltip Popup */}
                                  <div className="absolute -top-12 left-1/2 transform -translate-x-1/2 bg-slate-900 text-white text-xs font-bold tracking-wide px-3 py-1.5 rounded-lg opacity-0 group-hover:opacity-100 transition-all duration-200 whitespace-nowrap pointer-events-none z-50 shadow-xl border border-white/10">
                                    {formatTime(slot.start)} - {formatTime(slot.end)}
                                    <div className="absolute -bottom-1 left-1/2 transform -translate-x-1/2 w-2.5 h-2.5 bg-slate-900 rotate-45 border-r border-b border-white/10"></div>
                                  </div>
                                </div>
                              );
                            })}
                          </div>
                          
                          {/* --- DYNAMIC HOURLY SUMMARY CARD --- */}
                          {selectedStartTime && selectedEndTime && (
                             <div className="mt-4 p-4 rounded-xl border flex flex-col sm:flex-row sm:items-center justify-between gap-4 animate-in slide-in-from-top-2 duration-300 bg-slate-50 border-slate-200 dark:bg-slate-800/50 dark:border-white/10">
                               <div>
                                 <p className="text-[10px] uppercase tracking-wider font-bold mb-1 text-slate-500 dark:text-slate-400">Selected Range</p>
                                 <p className="font-bold text-pink-600">
                                   {formatTime(selectedStartTime)} <span className="text-xs font-medium mx-1 text-slate-400">to</span> {formatTime(selectedEndTime)}
                                 </p>
                               </div>
                               
                               <div className="flex items-center gap-6">
                                 <div className="sm:text-right">
                                   <p className="text-[10px] uppercase tracking-wider font-bold mb-1 text-slate-500 dark:text-slate-400">Duration</p>
                                   <p className="font-bold">
                                     {calculateDuration(selectedStartTime, selectedEndTime)}
                                   </p>
                                 </div>
                                 <button 
                                   onClick={() => { setSelectedStartTime(null); setSelectedEndTime(null); }}
                                   className="text-xs font-bold text-red-500 hover:text-red-600 hover:underline transition bg-red-500/10 px-3 py-2 rounded-lg"
                                 >
                                   Reset
                                 </button>
                               </div>
                             </div>
                          )}
                        </div>
                      )}

                      {/* --- FIXED SLOT MODE: GRID BUTTONS UI --- */}
                      {bookingMode === 'FIXED_SLOT' && (
                        <div className="grid grid-cols-2 gap-3">
                          {availableSlots.map((slot, idx) => {
                            const isSelected = selectedSlot?.start === slot.start;
                            return (
                              <button 
                                key={idx} 
                                disabled={!slot.available}
                                onClick={() => setSelectedSlot(slot)}
                                className={`flex flex-col items-center justify-center p-3 rounded-xl border transition-all ${
                                  !slot.available 
                                    ? 'bg-slate-100 border-slate-200 text-slate-500 dark:bg-slate-800 dark:border-white/10 dark:text-slate-400 opacity-60 cursor-not-allowed' 
                                    : isSelected
                                      ? 'bg-pink-600 border-pink-600 text-white shadow-md shadow-pink-600/20 scale-[0.98]'
                                      : 'bg-green-50 border-green-500/50 text-green-700 hover:border-green-500 hover:scale-[1.02] dark:bg-green-500/10 dark:text-green-400'
                                }`}
                              >
                                <span className={`text-sm font-bold ${!slot.available && 'line-through'}`}>
                                  {formatTime(slot.start)}
                                </span>
                                <span className="text-[11px] opacity-80 font-medium">
                                  to {formatTime(slot.end)}
                                </span>
                              </button>
                            );
                          })}
                        </div>
                      )}
                    </>
                  )}
                </div>
              )}

              {/* Dynamic Price Breakdown */}
              {selectedUnit && pricingDetails.base > 0 && (
                <div className="p-4 rounded-2xl mb-6 space-y-2 text-sm border animate-in fade-in duration-300 bg-slate-50 border-slate-200 dark:bg-slate-800 dark:border-white/10 transition-colors">
                  <div className="flex justify-between">
                    <span className="text-slate-500 dark:text-slate-400">
                      {bookingMode === 'HOURLY' ? 'Calculated Rate' : 'Base Price'}
                    </span>
                    <span className="font-semibold">₹{pricingDetails.base.toLocaleString('en-IN')}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-500 dark:text-slate-400">Security Deposit</span>
                    <span className="font-semibold">₹{pricingDetails.deposit.toLocaleString('en-IN')}</span>
                  </div>
                  <hr className="my-2 border-slate-200 dark:border-white/10" />
                  <div className="flex justify-between text-pink-600 font-black text-lg">
                    <span>Advance ({selectedUnit.pricing.advance_payment_percentage}%)</span>
                    <span>₹{pricingDetails.advance.toLocaleString('en-IN')}</span>
                  </div>
                </div>
              )}

              {/* Checkout Button */}
              <button 
                onClick={handleCheckout}
                disabled={bookingLoading || isCheckingSlots || !pricingDetails.isValid}
                className="w-full flex justify-center items-center py-4 cursor-pointer bg-pink-600 hover:bg-pink-500 text-white rounded-2xl font-black text-lg shadow-lg shadow-pink-600/30 transition-all disabled:opacity-50 disabled:cursor-not-allowed"
              >
                {bookingLoading ? (
                  <><Loader2 className="animate-spin mr-2" size={20} /> Processing...</>
                ) : (
                  <>Proceed to Payment <ChevronRight className="inline ml-1" size={20} /></>
                )}
              </button>
            </aside>
          </div>
          ) : (
            <div className="lg:col-span-4">
              <aside className="sticky top-24 p-8 rounded-3xl border shadow-xl transition-all duration-300 bg-gradient-to-br from-white via-slate-50 to-white border-slate-200 text-slate-700 dark:from-slate-900 dark:via-slate-800 dark:to-slate-900 dark:border-white/10 dark:text-slate-200">
                <div className="flex flex-col items-center text-center space-y-4">
                  <h3 className="text-2xl font-bold leading-snug">
                    Bookings are temporarily closed
                  </h3>
                  <p className="text-sm sm:text-base font-medium max-w-md">
                    Our booking system is taking a short break. Don’t worry we’ll be back
                    soon to help you plan your perfect event!
                  </p>
                </div>
              </aside>
            </div>
          )}
        </div>
      </main>

      {/* COMMON FOOTER IMPORTED HERE */}
      <Footer />

    </div>
  );
};

export default VenueDetail;