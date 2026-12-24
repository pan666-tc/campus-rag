package com.campusrag.controller;

import com.campusrag.dto.auth.LoginReq;
import com.campusrag.dto.auth.RegisterReq;
import com.campusrag.result.result;
import com.campusrag.service.AuthService;
import jakarta.validation.Valid;
import org.springframework.web.bind.annotation.*;

import java.util.Map;

/**
 * 认证接口（对齐图书管理项目 AuthController 写法）
 */
@RestController
@RequestMapping("/api/auth")
public class AuthController {

    private final AuthService authService;

    public AuthController(AuthService authService) {
        this.authService = authService;
    }

    @PostMapping("/register")
    public result<Void> register(@Valid @RequestBody RegisterReq req) {
        authService.register(req.getUsername(), req.getPassword(), req.getNickname());
        return result.success();
    }

    @PostMapping("/login")
    public result<Map<String, Object>> login(@Valid @RequestBody LoginReq req) {
        return result.success(authService.login(req.getUsername(), req.getPassword()));
    }
}
