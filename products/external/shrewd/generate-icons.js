const fs = require('fs');
const path = require('path');

// Create a simple SVG icon
const createIcon = (size) => {
  return `<svg width="${size}" height="${size}" viewBox="0 0 ${size} ${size}" fill="none" xmlns="http://www.w3.org/2000/svg">
    <rect width="${size}" height="${size}" rx="${size/8}" fill="#0ea5e9"/>
    <path d="M${size*0.2} ${size*0.3}L${size*0.4} ${size*0.5}L${size*0.8} ${size*0.2}" stroke="white" stroke-width="${size*0.05}" stroke-linecap="round" stroke-linejoin="round"/>
    <circle cx="${size*0.3}" cy="${size*0.7}" r="${size*0.08}" fill="white"/>
    <circle cx="${size*0.7}" cy="${size*0.7}" r="${size*0.08}" fill="white"/>
  </svg>`;
};

// Icon sizes needed for PWA
const sizes = [72, 96, 128, 144, 152, 192, 384, 512];

sizes.forEach(size => {
  const svg = createIcon(size);
  const filename = `public/icons/icon-${size}x${size}.png`;
  
  // For now, create SVG files (in production, you'd convert to PNG)
  const svgFilename = `public/icons/icon-${size}x${size}.svg`;
  fs.writeFileSync(svgFilename, svg);
  console.log(`Created ${svgFilename}`);
});

console.log('PWA icons generated!');
