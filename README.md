# Ni Yao's Resume Website

This is a static website showcasing my professional resume. The website is built using HTML, CSS, and JavaScript, and is designed to be responsive and modern.

## Project Context for AI Assistance

### Website Overview
- Domain: thelifeofni.com
- Hosting: Cloudflare Pages
- Repository: https://github.com/Ni-yao/thelifeofni
- Owner: Ni Yao (niyao.nyc@gmail.com)

### Key Components
1. **Profile Information**
   - Name: Ni Yao
   - Title: AI Solution Engineer at Microsoft
   - Location: New York, NY
   - Profile Photo: images/headshot-70.jpg

2. **Social Links**
   - LinkedIn: https://www.linkedin.com/in/niyao/
   - GitHub: https://github.com/Ni-yao

3. **File Structure**
   - `index.html`: Main website content
   - `404.html`: Shown at any address that does not exist
   - `styles.css`: Styling for `index.html`, `privacy.html` and `404.html`, including the print version
   - `script.js`: Marks the current section in the navigation
   - `images/`: Profile photo, project screenshots and the link preview image
   - `blog/`: Blog posts, with their own `styles.css`
   - `blog/archive/`: Older blog articles, many in one text file, because Cloudflare Pages limits the number of files per site
   - `functions/blog/[slug].js`: Shows an article from `blog/archive/` at its usual address (a Cloudflare Pages Function)
   - `_routes.json`: The addresses for which Cloudflare runs that function
   - `_headers`: Keeps the files in `blog/archive/` out of search results
   - `monitor.js`: Website monitoring script

4. **Design Elements**
   - Color Scheme: Blue on white (--blue: #1b49d4)
   - Font: Archivo (Google Fonts)
   - Layout: Label column on the left, detail on the right, one column on phones

### Recent Changes
- Added profile photo
- Updated social media links
- Implemented monitoring system
- Deployed to Cloudflare Pages

## Features

- Responsive design that works on all devices
- Smooth scrolling navigation
- Clean and professional layout
- Prints, or saves as PDF, as a plain two-page resume
- Link previews and search details in the page head

## Deployment

This website is deployed using Cloudflare Pages. Here's how to deploy it:

1. Push your code to a GitHub repository
2. Log in to your Cloudflare dashboard
3. Go to Pages > Create a project
4. Connect your GitHub repository
5. Configure your build settings:
   - Build command: (leave empty for static site)
   - Build output directory: `/` (root directory)
6. Click "Save and Deploy"

Your site will be automatically deployed to `https://thelifeofni.com`

## Local Development

To run this website locally:

1. Clone the repository
2. Open `index.html` in your web browser
3. Make changes to the files as needed
4. Test your changes locally before deploying

## File Structure

- `index.html` - Main HTML file
- `404.html` - Shown, with status 404, at any address that does not exist
- `styles.css` - CSS styles
- `script.js` - JavaScript functionality
- `blog/` - Blog posts and their styles
- `monitor.js` - Website monitoring script
- `README.md` - This documentation file
- `images/` - Directory containing website images
- `_redirects` - Sends the addresses of deleted files to the home page

## Customization

To customize the website:

1. Update the content in `index.html`
2. Modify styles in `styles.css`
3. Add or remove sections as needed
4. Update the contact information and social links

When you change `styles.css` or `script.js`, raise the `?v=` number on their links in `index.html`, `privacy.html` and `404.html`. Browsers keep these files for up to four hours, so without a new number a returning visitor sees the new page with the old styles.

To add a blog post, copy a recent one such as `blog/llm-slos.html` and change its title, description, address, date and text. The title, description and address each appear twice in the page head, and the date appears there and under the title. Then add a row to `blog/index.html` and a line to `sitemap.xml`. Leave `.html` out of the address in both the page head and the sitemap, because Cloudflare Pages redirects to the address without it. Scripts that a post links to go in `blog/code/`. When you change `blog/styles.css`, raise the `?v=` number on its link in every page in `blog/`.

When you delete a file from the site, add its address to `_redirects`. Cloudflare Pages can keep serving a deleted file for up to a week.

When the job title changes, update it in every place it appears in `index.html`: the `<title>`, the description, the `og:` tags, the JSON-LD block, the opening section and the Experience section.

## Monitoring

The website includes a monitoring system that:
- Checks website health every 5 minutes
- Logs response times and status codes
- Tracks uptime and performance
- Stores monitoring data in monitoring.log

To start monitoring:
```bash
npm start
```

## License

All rights reserved © 2024 Ni Yao 