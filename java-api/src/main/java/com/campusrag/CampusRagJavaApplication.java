package com.campusrag;

import org.mybatis.spring.annotation.MapperScan;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;

@SpringBootApplication
@MapperScan("com.campusrag.mapper")
public class CampusRagJavaApplication {

    public static void main(String[] args) {
        SpringApplication.run(CampusRagJavaApplication.class, args);
    }
}
