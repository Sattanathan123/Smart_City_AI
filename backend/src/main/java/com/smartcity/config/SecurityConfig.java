package com.smartcity.config;

import com.smartcity.security.JwtAuthFilter;
import jakarta.servlet.DispatcherType;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.HttpMethod;
import org.springframework.http.HttpStatus;
import org.springframework.security.authentication.AuthenticationManager;
import org.springframework.security.authentication.AuthenticationProvider;
import org.springframework.security.authentication.dao.DaoAuthenticationProvider;
import org.springframework.security.config.annotation.authentication.configuration.AuthenticationConfiguration;
import org.springframework.security.config.annotation.method.configuration.EnableMethodSecurity;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.config.annotation.web.configuration.EnableWebSecurity;
import org.springframework.security.config.http.SessionCreationPolicy;
import org.springframework.security.core.userdetails.UserDetailsService;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.security.web.SecurityFilterChain;
import org.springframework.security.web.authentication.HttpStatusEntryPoint;
import org.springframework.security.web.authentication.UsernamePasswordAuthenticationFilter;
import org.springframework.security.web.util.matcher.RegexRequestMatcher;
import org.springframework.web.cors.CorsConfiguration;
import org.springframework.web.cors.CorsConfigurationSource;
import org.springframework.web.cors.UrlBasedCorsConfigurationSource;

import java.util.List;

@Configuration
@EnableWebSecurity
@EnableMethodSecurity
public class SecurityConfig {

    private final JwtAuthFilter jwtAuthFilter;
    private final UserDetailsService userDetailsService;

    public SecurityConfig(JwtAuthFilter jwtAuthFilter, UserDetailsService userDetailsService) {
        this.jwtAuthFilter = jwtAuthFilter;
        this.userDetailsService = userDetailsService;
    }

    @Bean
    public SecurityFilterChain filterChain(HttpSecurity http) throws Exception {
        http
            .csrf(csrf -> csrf.disable())
            .cors(cors -> cors.configurationSource(corsConfigurationSource()))
            .sessionManagement(session -> session.sessionCreationPolicy(SessionCreationPolicy.STATELESS))
            .exceptionHandling(ex -> ex
                .authenticationEntryPoint(new HttpStatusEntryPoint(HttpStatus.UNAUTHORIZED))
            )
            .authorizeHttpRequests(auth -> auth
                .dispatcherTypeMatchers(DispatcherType.ASYNC, DispatcherType.ERROR).permitAll()
                .requestMatchers(HttpMethod.OPTIONS, "/**").permitAll()
                .requestMatchers("/api/auth/**", "/auth/**").permitAll()
                .requestMatchers("/ws-notifications/**", "/api/ws-notifications/**").permitAll()
                .requestMatchers(HttpMethod.GET, "/uploads/**").permitAll()
                .requestMatchers(new RegexRequestMatcher("^/[^/]+\\.(png|jpg|jpeg|gif|webp|mp4|webm|mov|avi|mkv)$", HttpMethod.GET.name())).permitAll()

                // Admin only
                .requestMatchers("/api/admin/**", "/admin/**").hasRole("ADMIN")
                .requestMatchers("/api/export/audit-logs", "/export/audit-logs").hasRole("ADMIN")

                // Officer workspace
                .requestMatchers("/api/officer/**").hasRole("DEPARTMENT_OFFICER")

                // Notifications (authenticated users; controller scopes to caller's user/role)
                .requestMatchers("/api/notifications/**", "/notifications/**").authenticated()

                // Reports & Exports
                .requestMatchers(HttpMethod.GET, "/api/reports/complaint/**", "/reports/complaint/**").hasAnyRole("ADMIN", "DEPARTMENT_OFFICER", "CITIZEN")
                .requestMatchers("/api/reports/**", "/reports/**").hasAnyRole("ADMIN", "DEPARTMENT_OFFICER")
                .requestMatchers("/api/export/**", "/export/**").hasAnyRole("ADMIN", "DEPARTMENT_OFFICER")

                // Executive Dashboard, Analytics, Weather & ML Predictions (Admin & Officer)
                .requestMatchers("/api/dashboard/**", "/dashboard/**").hasAnyRole("ADMIN", "DEPARTMENT_OFFICER")
                .requestMatchers("/api/analytics/**", "/analytics/**").hasAnyRole("ADMIN", "DEPARTMENT_OFFICER")
                .requestMatchers("/api/weather/**", "/weather/**").hasAnyRole("ADMIN", "DEPARTMENT_OFFICER")
                .requestMatchers("/api/gis/**", "/gis/**").hasAnyRole("ADMIN", "DEPARTMENT_OFFICER")
                .requestMatchers("/api/predict/**", "/predict/**").hasAnyRole("ADMIN", "DEPARTMENT_OFFICER")

                // Alerts
                .requestMatchers(HttpMethod.GET, "/api/alerts", "/api/alerts/**", "/alerts", "/alerts/**").hasAnyRole("ADMIN", "DEPARTMENT_OFFICER", "CITIZEN")
                .requestMatchers(HttpMethod.POST, "/api/alerts", "/api/alerts/**", "/alerts", "/alerts/**").hasAnyRole("ADMIN", "DEPARTMENT_OFFICER")
                .requestMatchers(HttpMethod.DELETE, "/api/alerts/**", "/alerts/**").hasAnyRole("ADMIN", "DEPARTMENT_OFFICER")

                // Projects
                .requestMatchers(HttpMethod.GET, "/api/projects", "/api/projects/**", "/projects", "/projects/**").hasAnyRole("ADMIN", "DEPARTMENT_OFFICER")
                .requestMatchers(HttpMethod.POST, "/api/projects", "/api/projects/**", "/projects", "/projects/**").hasAnyRole("ADMIN", "DEPARTMENT_OFFICER")
                .requestMatchers(HttpMethod.PUT, "/api/projects/**", "/projects/**").hasAnyRole("ADMIN", "DEPARTMENT_OFFICER")
                .requestMatchers(HttpMethod.DELETE, "/api/projects/**", "/projects/**").hasRole("ADMIN")
                .requestMatchers(HttpMethod.PATCH, "/api/projects/**", "/projects/**").hasRole("ADMIN")

                // Complaints
                .requestMatchers(HttpMethod.GET, "/api/complaints", "/complaints").hasAnyRole("ADMIN", "DEPARTMENT_OFFICER")
                .requestMatchers(HttpMethod.GET, "/api/complaints/user/**", "/complaints/user/**").hasAnyRole("ADMIN", "DEPARTMENT_OFFICER", "CITIZEN")
                .requestMatchers(HttpMethod.GET, "/api/complaints/**", "/complaints/**").hasAnyRole("ADMIN", "DEPARTMENT_OFFICER", "CITIZEN")
                .requestMatchers(HttpMethod.POST, "/api/complaints", "/api/complaints/**", "/complaints", "/complaints/**").hasAnyRole("ADMIN", "DEPARTMENT_OFFICER", "CITIZEN")
                .requestMatchers(HttpMethod.PATCH, "/api/complaints/**", "/complaints/**").hasAnyRole("ADMIN", "DEPARTMENT_OFFICER")
                .requestMatchers(HttpMethod.PUT, "/api/complaints/**", "/complaints/**").hasAnyRole("ADMIN", "DEPARTMENT_OFFICER")

                .anyRequest().authenticated()
            )
            .authenticationProvider(authenticationProvider())
            .addFilterBefore(jwtAuthFilter, UsernamePasswordAuthenticationFilter.class);

        return http.build();
    }

    @Bean
    public CorsConfigurationSource corsConfigurationSource() {
        CorsConfiguration config = new CorsConfiguration();
        config.setAllowedOriginPatterns(List.of("*"));
        config.setAllowedMethods(List.of("GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS"));
        config.setAllowedHeaders(List.of("*"));
        config.setAllowCredentials(true);
        UrlBasedCorsConfigurationSource source = new UrlBasedCorsConfigurationSource();
        source.registerCorsConfiguration("/**", config);
        return source;
    }

    @Bean
    public AuthenticationProvider authenticationProvider() {
        DaoAuthenticationProvider provider = new DaoAuthenticationProvider();
        provider.setUserDetailsService(userDetailsService);
        provider.setPasswordEncoder(passwordEncoder());
        return provider;
    }

    @Bean
    public AuthenticationManager authenticationManager(AuthenticationConfiguration config) throws Exception {
        return config.getAuthenticationManager();
    }

    @Bean
    public PasswordEncoder passwordEncoder() {
        return new BCryptPasswordEncoder();
    }
}
