const loginForm = document.getElementById('loginForm');
const alertBox = document.getElementById('alert');
const loginButton = document.getElementById('loginButton');
const passwordInput = document.getElementById('password');
const togglePasswordBtn = document.getElementById('togglePassword');

if (togglePasswordBtn && passwordInput) {
    togglePasswordBtn.addEventListener('click', () => {
        const isHidden = passwordInput.type === 'password';
        passwordInput.type = isHidden ? 'text' : 'password';
        togglePasswordBtn.textContent = isHidden ? 'Ocultar' : 'Ver';
        togglePasswordBtn.setAttribute('aria-label', isHidden ? 'Ocultar contraseña' : 'Mostrar contraseña');
    });
}

async function tryRestoreSession() {
    const storedRefreshToken = localStorage.getItem('hkrelhr_refresh_token') || sessionStorage.getItem('hkrelhr_refresh_token');
    if (!storedRefreshToken) {
        return;
    }

    try {
        const response = await fetch('/api/v1/users/refresh', {
            method: 'POST',
            credentials: 'same-origin',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ refresh_token: storedRefreshToken })
        });

        if (!response.ok) {
            throw new Error('No se pudo restaurar la sesion');
        }

        const data = await response.json();
        localStorage.setItem('hkrelhr_access_token', data.access_token);
        localStorage.setItem('hkrelhr_refresh_token', data.refresh_token);
        localStorage.setItem('hkrelhr_user', JSON.stringify(data.user));
        sessionStorage.setItem('hkrelhr_access_token', data.access_token);
        sessionStorage.setItem('hkrelhr_refresh_token', data.refresh_token);
        sessionStorage.setItem('hkrelhr_user', JSON.stringify(data.user));
        window.location.href = '/dashboard';
    } catch (err) {
        localStorage.removeItem('hkrelhr_access_token');
        localStorage.removeItem('hkrelhr_refresh_token');
        localStorage.removeItem('hkrelhr_user');
        sessionStorage.removeItem('hkrelhr_access_token');
        sessionStorage.removeItem('hkrelhr_refresh_token');
        sessionStorage.removeItem('hkrelhr_user');
    }
}

tryRestoreSession();

loginForm.addEventListener('submit', async function (event) {
    event.preventDefault();
    alertBox.classList.add('hidden');
    loginButton.disabled = true;
    loginButton.textContent = 'Validando...';

    const username = document.getElementById('username').value.trim();
    const password = document.getElementById('password').value.trim();

    if (!username || !password) {
        showError('Completa usuario y contraseña.');
        resetButton();
        return;
    }

    try {
        const response = await fetch('/api/v1/users/login', {
            method: 'POST',
            credentials: 'same-origin',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ username, password })
        });

        if (!response.ok) {
            const error = await response.json();
            showError(error.detail || 'Error de autenticación.');
            resetButton();
            return;
        }

        const data = await response.json();
        localStorage.setItem('hkrelhr_access_token', data.access_token);
        localStorage.setItem('hkrelhr_refresh_token', data.refresh_token);
        localStorage.setItem('hkrelhr_user', JSON.stringify(data.user));
        sessionStorage.setItem('hkrelhr_access_token', data.access_token);
        sessionStorage.setItem('hkrelhr_refresh_token', data.refresh_token);
        sessionStorage.setItem('hkrelhr_user', JSON.stringify(data.user));

        window.location.href = '/dashboard';
    } catch (err) {
        showError('No se pudo conectar con el servidor.');
        console.error(err);
    } finally {
        resetButton();
    }
});

function showError(message) {
    alertBox.textContent = message;
    alertBox.classList.remove('hidden');
}

function resetButton() {
    loginButton.disabled = false;
    loginButton.textContent = 'Entrar';
}
