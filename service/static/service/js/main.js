// Wait for DOM
document.addEventListener('DOMContentLoaded', () => {
    // Hide loader
    const loader = document.querySelector('.loader-wrapper');
    if (loader) {
        setTimeout(() => {
            loader.style.opacity = '0';
            setTimeout(() => {
                loader.style.display = 'none';
            }, 500);
        }, 800);
    }

    // Initialize Toasts
    var toastElList = [].slice.call(document.querySelectorAll('.toast'))
    var toastList = toastElList.map(function (toastEl) {
        return new bootstrap.Toast(toastEl, { delay: 4000 })
    });
    toastList.forEach(toast => toast.show());

    // GSAP Animations (if GSAP is loaded)
    if (typeof gsap !== 'undefined') {
        gsap.from('.gsap-hero', {
            y: 50,
            opacity: 0,
            duration: 1,
            ease: 'power3.out',
            stagger: 0.2
        });
        
        gsap.from('.glass-card', {
            y: 30,
            opacity: 0,
            duration: 0.8,
            ease: 'back.out(1.7)',
            stagger: 0.1,
            delay: 0.5
        });
    }

    // Animated Counters
    const counters = document.querySelectorAll('.counter-value, .js-counter');
    counters.forEach(counter => {
        const targetRaw = counter.getAttribute('data-target') ?? counter.getAttribute('data-count') ?? '0';
        const prefix = counter.getAttribute('data-prefix') || '';
        const suffix = counter.getAttribute('data-suffix') || '';
        const target = Number.parseFloat(targetRaw) || 0;
        const decimals = String(targetRaw).includes('.') ? 2 : 0;

        const updateCount = () => {
            const current = Number.parseFloat(counter.textContent.replace(/[^0-9.-]/g, '')) || 0;
            const speed = 28;
            const delta = (target - current) / speed;
            const nextValue = Math.abs(target - current) < 0.5 ? target : current + delta;

            counter.textContent = `${prefix}${decimals ? nextValue.toFixed(decimals) : Math.round(nextValue)}${suffix}`;

            if (Math.abs(target - nextValue) >= 0.5) {
                requestAnimationFrame(updateCount);
            } else {
                counter.textContent = `${prefix}${decimals ? target.toFixed(decimals) : Math.round(target)}${suffix}`;
            }
        };

        const observer = new IntersectionObserver((entries) => {
            if (entries[0].isIntersecting) {
                updateCount();
                observer.disconnect();
            }
        }, { threshold: 0.4 });

        observer.observe(counter);
    });
});
