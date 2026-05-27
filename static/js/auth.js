// Import API functions
import { authAPI } from './api.js';

// Check authentication on page load
document.addEventListener('DOMContentLoaded', function() {
    // Redirect if already logged in
    checkAuthStatus();
    
    // Setup form handlers
    setupFormHandlers();
});

// Check authentication status
function checkAuthStatus() {
    const token = localStorage.getItem('token');
    const currentPage = window.location.pathname;
    
    // Pages that require authentication
    const protectedPages = ['dashboard.html', 'profile.html'];
    
    // Pages that should redirect if already logged in
    const authPages = ['login.html', 'signup.html', 'index.html'];
    
    const isProtectedPage = protectedPages.some(page => currentPage.includes(page));
    const isAuthPage = authPages.some(page => currentPage.includes(page));
    
    if (token && isAuthPage) {
        // Already logged in, redirect to dashboard
        window.location.href = 'dashboard.html';
    } else if (!token && isProtectedPage) {
        // Not logged in, redirect to login
        window.location.href = 'login.html';
    }
}

// Setup form handlers
function setupFormHandlers() {
    // Login form
    const loginForm = document.getElementById('loginForm');
    if (loginForm) {
        loginForm.addEventListener('submit', handleLogin);
    }
    
    // Signup form
    const signupForm = document.getElementById('signupForm');
    if (signupForm) {
        signupForm.addEventListener('submit', handleSignup);
    }
    
    // Logout button
    const logoutBtn = document.getElementById('logoutBtn');
    if (logoutBtn) {
        logoutBtn.addEventListener('click', handleLogout);
    }
}

// Handle login
async function handleLogin(e) {
    e.preventDefault();
    
    const email = document.getElementById('email').value;
    const password = document.getElementById('password').value;
    const alertDiv = document.getElementById('alert');
    
    // Basic validation
    if (!email || !password) {
        showAlert(alertDiv, 'Please fill in all fields', 'error');
        return;
    }
    
    // Show loading state
    const submitBtn = e.target.querySelector('button[type="submit"]');
    const originalText = submitBtn.innerHTML;
    submitBtn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Logging in...';
    submitBtn.disabled = true;
    
    try {
        // For demo/testing - Remove this when backend is ready
        if (isDemoMode()) {
            handleDemoLogin(email, password, alertDiv, submitBtn, originalText);
            return;
        }
        
        // Real API call (when backend is ready)
        const result = await authAPI.login({ email, password });
        
        if (result.success) {
            // Store token and user data
            localStorage.setItem('token', result.token);
            localStorage.setItem('user', JSON.stringify(result.user));
            
            showAlert(alertDiv, 'Login successful! Redirecting...', 'success');
            
            // Redirect to dashboard
            setTimeout(() => {
                window.location.href = 'dashboard.html';
            }, 1500);
        } else {
            showAlert(alertDiv, result.error || 'Invalid email or password!', 'error');
            submitBtn.innerHTML = originalText;
            submitBtn.disabled = false;
        }
    } catch (error) {
        console.error('Login error:', error);
        showAlert(alertDiv, 'Login failed. Please try again.', 'error');
        submitBtn.innerHTML = originalText;
        submitBtn.disabled = false;
    }
}

// Handle signup
async function handleSignup(e) {
    e.preventDefault();
    
    const username = document.getElementById('username').value;
    const email = document.getElementById('email').value;
    const password = document.getElementById('password').value;
    const confirmPassword = document.getElementById('confirmPassword').value;
    const alertDiv = document.getElementById('alert');
    
    // Validation
    const validationError = validateSignupForm(username, email, password, confirmPassword);
    if (validationError) {
        showAlert(alertDiv, validationError, 'error');
        return;
    }
    
    // Show loading state
    const submitBtn = e.target.querySelector('button[type="submit"]');
    const originalText = submitBtn.innerHTML;
    submitBtn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Creating account...';
    submitBtn.disabled = true;
    
    try {
        // For demo/testing - Remove this when backend is ready
        if (isDemoMode()) {
            handleDemoSignup(username, email, password, alertDiv, submitBtn, originalText);
            return;
        }
        
        // Real API call (when backend is ready)
        const result = await authAPI.register({ username, email, password });
        
        if (result.success) {
            // Store token and user data
            localStorage.setItem('token', result.token);
            localStorage.setItem('user', JSON.stringify(result.user));
            
            showAlert(alertDiv, 'Account created successfully! Redirecting...', 'success');
            
            // Redirect to dashboard
            setTimeout(() => {
                window.location.href = 'dashboard.html';
            }, 1500);
        } else {
            showAlert(alertDiv, result.error || 'Registration failed!', 'error');
            submitBtn.innerHTML = originalText;
            submitBtn.disabled = false;
        }
    } catch (error) {
        console.error('Signup error:', error);
        showAlert(alertDiv, 'Registration failed. Please try again.', 'error');
        submitBtn.innerHTML = originalText;
        submitBtn.disabled = false;
    }
}

// Handle logout
function handleLogout() {
    if (confirm('Are you sure you want to logout?')) {
        localStorage.removeItem('token');
        localStorage.removeItem('user');
        window.location.href = 'login.html';
    }
}

// Form validation
function validateSignupForm(username, email, password, confirmPassword) {
    if (!username || !email || !password || !confirmPassword) {
        return 'All fields are required!';
    }
    
    if (password !== confirmPassword) {
        return 'Passwords do not match!';
    }
    
    if (password.length < 6) {
        return 'Password must be at least 6 characters!';
    }
    
    if (!validateEmail(email)) {
        return 'Please enter a valid email address!';
    }
    
    if (username.length < 3) {
        return 'Username must be at least 3 characters!';
    }
    
    return null;
}

// Email validation
function validateEmail(email) {
    const re = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
    return re.test(email);
}

// Check if in demo mode (no backend)
function isDemoMode() {
    return !window.API_BASE_URL || window.API_BASE_URL.includes('localhost:5000');
}

// Demo login (for frontend testing)
function handleDemoLogin(email, password, alertDiv, submitBtn, originalText) {
    // Get stored users from localStorage
    const users = JSON.parse(localStorage.getItem('demoUsers') || '[]');
    
    // Find user by email
    const user = users.find(u => u.email === email);
    
    if (!user) {
        showAlert(alertDiv, 'User not found. Please sign up first.', 'error');
        submitBtn.innerHTML = originalText;
        submitBtn.disabled = false;
        return;
    }
    
    // Check password (case-sensitive)
    if (user.password !== password) {
        showAlert(alertDiv, 'Invalid password!', 'error');
        submitBtn.innerHTML = originalText;
        submitBtn.disabled = false;
        return;
    }
    
    // Create demo token
    const token = 'demo_token_' + Date.now();
    const userData = {
        id: user.id,
        username: user.username,
        email: user.email,
        daily_calorie_goal: 2000
    };
    
    // Store in localStorage
    localStorage.setItem('token', token);
    localStorage.setItem('user', JSON.stringify(userData));
    
    showAlert(alertDiv, 'Login successful! Redirecting...', 'success');
    submitBtn.innerHTML = '<i class="fas fa-check"></i> Success!';
    
    setTimeout(() => {
        window.location.href = 'dashboard.html';
    }, 1500);
}

// Demo signup (for frontend testing)
function handleDemoSignup(username, email, password, alertDiv, submitBtn, originalText) {
    // Get existing users
    const users = JSON.parse(localStorage.getItem('demoUsers') || '[]');
    
    // Check if email already exists
    if (users.some(u => u.email === email)) {
        showAlert(alertDiv, 'Email already registered!', 'error');
        submitBtn.innerHTML = originalText;
        submitBtn.disabled = false;
        return;
    }
    
    // Check if username already exists
    if (users.some(u => u.username === username)) {
        showAlert(alertDiv, 'Username already taken!', 'error');
        submitBtn.innerHTML = originalText;
        submitBtn.disabled = false;
        return;
    }
    
    // Create new user
    const newUser = {
        id: Date.now(),
        username,
        email,
        password, // Store password (in real app, this should be hashed)
        created_at: new Date().toISOString()
    };
    
    // Add to users array
    users.push(newUser);
    localStorage.setItem('demoUsers', JSON.stringify(users));
    
    // Create demo token
    const token = 'demo_token_' + newUser.id;
    const userData = {
        id: newUser.id,
        username: newUser.username,
        email: newUser.email,
        daily_calorie_goal: 2000
    };
    
    // Store in localStorage
    localStorage.setItem('token', token);
    localStorage.setItem('user', JSON.stringify(userData));
    
    showAlert(alertDiv, 'Account created successfully! Redirecting...', 'success');
    submitBtn.innerHTML = '<i class="fas fa-check"></i> Success!';
    
    setTimeout(() => {
        window.location.href = 'dashboard.html';
    }, 1500);
}

// Show alert message
export function showAlert(element, message, type) {
    if (!element) return;
    
    element.textContent = message;
    element.className = `alert alert-${type}`;
    element.style.display = 'block';
    
    // Auto-hide after 5 seconds
    setTimeout(() => {
        element.style.display = 'none';
    }, 5000);
}

// Export for use in other files
export { checkAuthStatus };