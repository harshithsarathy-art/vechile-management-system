/* auth.js - premium authentication page interactivity */

document.addEventListener('DOMContentLoaded', () => {
  // Initialize particles on the hero visual section
  initParticles();

  // Password Visibility Toggle
  initPasswordToggle();

  // Button Submit Spinner/Loading state
  initFormSubmitLoading();

  // Premium Entrance & Idle animations with GSAP
  initAnimations();
});

/**
 * Dynamically creates premium moving particle elements in the hero visual background
 */
function initParticles() {
  const container = document.querySelector('.particles-container');
  if (!container) return;

  const numParticles = 25;
  for (let i = 0; i < numParticles; i++) {
    const particle = document.createElement('div');
    particle.classList.add('particle');

    // Randomize dimensions, offsets, and timing
    const size = Math.random() * 5 + 2; // 2px to 7px
    const leftOffset = Math.random() * 100; // 0% to 100%
    const duration = Math.random() * 12 + 8; // 8s to 20s
    const delay = Math.random() * -20; // negative delay to prevent all starting at once

    particle.style.width = `${size}px`;
    particle.style.height = `${size}px`;
    particle.style.left = `${leftOffset}%`;
    particle.style.animationDuration = `${duration}s`;
    particle.style.animationDelay = `${delay}s`;

    container.appendChild(particle);
  }
}

/**
 * Adds show/hide functionality to password fields with interactive icons
 */
function initPasswordToggle() {
  const toggles = document.querySelectorAll('.password-toggle');
  toggles.forEach(toggle => {
    toggle.addEventListener('click', function() {
      const input = this.closest('.input-group').querySelector('input');
      const icon = this.querySelector('i');
      if (input && icon) {
        if (input.type === 'password') {
          input.type = 'text';
          icon.classList.remove('fa-eye');
          icon.classList.add('fa-eye-slash');
        } else {
          input.type = 'password';
          icon.classList.remove('fa-eye-slash');
          icon.classList.add('fa-eye');
        }
      }
    });
  });
}

/**
 * Handles showing the spinner and disabling the sign in button during submission
 */
function initFormSubmitLoading() {
  const forms = document.querySelectorAll('form');

  forms.forEach(form => {
    form.addEventListener('submit', function() {
      if (!form.checkValidity()) return;

      const submitBtn = form.querySelector('button[type="submit"]');
      if (!submitBtn) return;

      submitBtn.disabled = true;

      const spinner = submitBtn.querySelector('.spinner-border');
      const arrowIcon = submitBtn.querySelector('i');
      const btnText = submitBtn.querySelector('span');

      if (spinner) spinner.classList.remove('d-none');
      if (arrowIcon) arrowIcon.classList.add('d-none');
      if (btnText) btnText.textContent = 'Please wait...';

      setTimeout(() => {
        submitBtn.disabled = false;
        if (spinner) spinner.classList.add('d-none');
        if (arrowIcon) arrowIcon.classList.remove('d-none');
        if (btnText) {
          if (submitBtn.closest('#registerForm')) {
            btnText.textContent = 'Create Account';
          } else {
            btnText.textContent = 'Sign In';
          }
        }
      }, 5000);
    });
  });
}

/**
 * Sets up luxury animations using GSAP (GreenSock Animation Platform)
 */
function initAnimations() {
  if (typeof gsap === 'undefined') return;

  // Staggered fade in for the right-side login/register card container
  gsap.from('.login-card', {
    duration: 1.0,
    opacity: 0,
    y: 40,
    ease: 'power4.out',
    delay: 0.1
  });

  // Staggered cascade fade in for form elements
  gsap.from('.login-card form > *:not(button[type="submit"])', {
    duration: 0.8,
    opacity: 0,
    y: 15,
    stagger: 0.08,
    ease: 'power3.out',
    delay: 0.35
  });

  // Staggered fade in and slide for the left-side hero text & icons
  gsap.from('.login-split .left-content > *', {
    duration: 1.2,
    opacity: 0,
    x: -30,
    stagger: 0.15,
    ease: 'power3.out'
  });

  // Gentle breathing/floating effect for the hero visual elements
  gsap.to('.login-split .left-content', {
    duration: 6,
    y: '-=10',
    repeat: -1,
    yoyo: true,
    ease: 'sine.inOut'
  });

  // Fluid floating effect for the car visual container (out-of-sync for organic depth)
  gsap.to('.car-visual-container', {
    duration: 5,
    y: '-=15',
    repeat: -1,
    yoyo: true,
    ease: 'sine.inOut',
    delay: 0.5
  });
}
