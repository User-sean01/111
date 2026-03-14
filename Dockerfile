# --- Stage 1: Build the React app ---
# Use an official Node.js image as the base. 'AS build' names this stage for later reference.
FROM node:20-alpine AS build

# Create a working directory inside the container
WORKDIR /app

# Copy package.json and package-lock.json into the working directory
# This lets Docker cache dependencies and only reinstall when these files change.
COPY package*.json ./

# Install project dependencies
RUN npm install

# Copy all project files into the working directory
COPY . .

# Run the build command to generate production-ready static files
RUN npm run build

# --- Stage 2: Serve the built app ---
# Use a lightweight Nginx image to serve the static files
FROM nginx:stable-alpine

# Copy the built static files from the 'build' stage into Nginx's web root
COPY --from=build /app/dist /usr/share/nginx/html

# Nginx reverse proxy: forward /api requests to backend:8000
COPY docker/nginx.conf /etc/nginx/conf.d/default.conf

# Expose port 80, the default HTTP port for Nginx
EXPOSE 80

# Command to run when the container starts: start Nginx in the foreground
CMD ["nginx", "-g", "daemon off;"]