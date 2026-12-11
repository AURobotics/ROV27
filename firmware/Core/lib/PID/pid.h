#pragma once
// depth PID parameters obtained from matlab simulation: 600, 100, 120
class PID {
private:
  float kp;
  float ki;
  float kd;
  float integral = 0;
  float past_error;
  float past_time = -1;
  float set_point;

public:
  float max_output; // for normalization
  float anti_windup_threshold;

  PID(float Kp, float Ki, float Kd, float max_output);

  PID(float Kp, float Ki, float Kd, float max_output,
      float anti_windup_threshold);

  void setPoint(float set_point, bool reset_status);

  float loop(float depth, float curr_time);

  float loop_normalized(float depth, float curr_time);
};
