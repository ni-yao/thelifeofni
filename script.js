// Marks the navigation link for the section being read.
const sections = [...document.querySelectorAll('main > section')];
const navLinks = [...document.querySelectorAll('nav a[href^="#"]')];

function markCurrentSection() {
    // The last section is too short to reach the reading line, so the end of the page counts as reaching it.
    const atEnd = window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 2;
    const readingLine = window.innerHeight * 0.35;
    const current = atEnd
        ? sections[sections.length - 1]
        : sections.filter(section => section.getBoundingClientRect().top <= readingLine).pop();

    navLinks.forEach(link => {
        if (current && link.hash === `#${current.id}`) {
            link.setAttribute('aria-current', 'true');
        } else {
            link.removeAttribute('aria-current');
        }
    });
}

window.addEventListener('scroll', markCurrentSection, { passive: true });
window.addEventListener('resize', markCurrentSection);
markCurrentSection();
